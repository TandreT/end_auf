import os
import httpx
import re
from bs4 import BeautifulSoup
from config import config
from utils import log

async def upload_image(image_path: str) -> int | None:
    if not os.path.exists(image_path):
        log.warning(f"Image path does not exist: {image_path}")
        return None
    url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/media"
    auth = (config.WP_USERNAME, config.WP_APP_PASSWORD)
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            with open(image_path, "rb") as f:
                files = {"file": (os.path.basename(image_path), f, "image/jpeg")}
                resp = await client.post(url, auth=auth, files=files)
                if resp.status_code == 201:
                    media_id = resp.json()["id"]
                    log.info(f"Successfully uploaded image: {image_path} (ID: {media_id})")
                    return media_id
                else:
                    log.error(f"Failed to upload image. Status: {resp.status_code}, Response: {resp.text}")
    except Exception as e:
        log.error(f"Error uploading image {image_path}: {e}")
    return None

async def get_recent_posts():
    url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/posts?per_page=15&status=publish"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                return [{"title": p["title"]["rendered"], "link": p["link"]} for p in resp.json()]
            else:
                log.warning(f"Failed to fetch recent posts. Status: {resp.status_code}")
    except Exception as e:
        log.error(f"Error fetching recent posts: {e}")
    return []

def apply_internal_linking(html_content: str, recent_posts: list) -> str:
    if not recent_posts: return html_content
    content = html_content
    linked_count = 0
    # Sort posts by title length to match longer/more specific keywords first
    sorted_posts = sorted(recent_posts, key=lambda x: len(x["title"]), reverse=True)
    
    for post in sorted_posts:
        if linked_count >= 2: break
        # Extract a meaningful keyword (word > 6 chars)
        keywords = [w.strip(",.!:;\"") for w in post["title"].split() if len(w) > 6]
        if not keywords: continue
        
        kw = keywords[0]
        # Use a safe regex to match the keyword only in text (not inside < >)
        # Instead of complex look-behind, we'll match and replace carefully
        pattern = re.compile(r'\b(' + re.escape(kw) + r')\b', re.IGNORECASE)
        
        # Simple check to avoid linking if already linked or inside a tag
        if f'href="{post["link"]}"' not in content:
            # We replace only the first occurrence that isn't inside a tag
            # A more robust professional way is to use BeautifulSoup to only target text nodes
            soup = BeautifulSoup(content, 'html.parser')
            replaced = False
            for text_node in soup.find_all(string=True):
                if text_node.parent.name not in ['a', 'script', 'style', 'h1', 'h2', 'h3']:
                    if pattern.search(text_node):
                        new_text = pattern.sub(f'<a href="{post["link"]}">\\1</a>', text_node, count=1)
                        text_node.replace_with(BeautifulSoup(new_text, 'html.parser'))
                        replaced = True
                        break
            if replaced:
                content = str(soup)
                linked_count += 1
                log.info(f"Applied internal link for keyword: {kw}")
    return content

def process_content_markers(content: str, image_url: str = None) -> str:
    """
    Handles [[IMG_N]] markers in the content.
    Currently, we fallback to removing them or placing the featured image if appropriate.
    In the future, this can be expanded to support multiple image injections.
    """
    # For now, we simply remove the markers to keep the text clean
    # Professional touch: ensure we don't leave broken tags
    clean_content = re.sub(r'\[\[IMG_\d+\]\]', '', content)
    # Remove multiple empty lines that might result from marker removal
    clean_content = re.sub(r'\n\s*\n', '\n\n', clean_content)
    return clean_content.strip()

async def publish_post(title: str, content: str, category_id: int, featured_image_id: int = None, tags: list = None, seo_desc: str = None) -> str | None:
    url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/posts"
    auth = (config.WP_USERNAME, config.WP_APP_PASSWORD)
    
    # Pre-processing
    processed_content = process_content_markers(content)
    recent = await get_recent_posts()
    final_content = apply_internal_linking(processed_content, recent)
    
    post_data = {
        "title": title,
        "content": final_content,
        "categories": [category_id],
        "status": "publish",
        "excerpt": seo_desc if seo_desc else ""
    }
    
    if featured_image_id: 
        post_data["featured_media"] = featured_image_id
    
    if tags:
        # Note: WordPress API expects tag IDs, not names. 
        # For simplicity, we might skip tags or implement tag-to-id resolution.
        pass

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, auth=auth, json=post_data)
            if resp.status_code == 201:
                post_url = resp.json()["link"]
                log.info(f"Successfully published post: {title} -> {post_url}")
                return post_url
            else:
                log.error(f"Failed to publish post. Status: {resp.status_code}, Response: {resp.text}")
    except Exception as e:
        log.error(f"Error publishing post {title}: {e}")
    return None

async def publish_article(title: str, body: str, category_id: int, image_path: str, source_url: str = None, tags: list = None, seo_desc: str = None) -> str | None:
    log.info(f"Starting publication process for article: {title}")
    img_id = await upload_image(image_path)
    if not img_id:
        log.warning(f"Proceeding with publication without featured image for: {title}")
    
    post_url = await publish_post(title, body, category_id, img_id, tags, seo_desc)
    
    # Cleanup: Delete local image after upload to WP
    if img_id and image_path and os.path.exists(image_path):
        try:
            os.remove(image_path)
            log.info(f"Cleaned up local image: {image_path}")
        except Exception as e:
            log.warning(f"Failed to delete local image {image_path}: {e}")
            
    return post_url
