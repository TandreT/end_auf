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

async def get_categories():
    """Fetches categories from WordPress."""
    url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/categories?per_page=100"
    auth = (config.WP_USERNAME, config.WP_APP_PASSWORD)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, auth=auth)
            if resp.status_code == 200:
                return [{"id": c["id"], "name": c["name"]} for c in resp.json()]
            else:
                log.warning(f"Failed to fetch categories. Status: {resp.status_code}")
    except Exception as e:
        log.error(f"Error fetching categories: {e}")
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

async def process_content_markers(content: str, inline_images: list = None) -> str:
    """
    Handles [[IMG_N]] markers in the content by uploading the source images 
    to WordPress and replacing markers with actual <img> tags.
    Now includes FLUX processing for each image.
    """
    if not inline_images:
        return re.sub(r'\[\[IMG_\d+\]\]', '', content)
    
    final_content = content
    from image_handler import _download_image, process_image_with_flux
    import uuid
    from config import UPLOADS_DIR
    
    for i, img_url in enumerate(inline_images):
        marker = f"[[IMG_{i+1}]]"
        if marker in final_content:
            log.info(f"Processing inline image {i+1}: {img_url[:50]}...")
            
            tmp_name = f"inline_{uuid.uuid4().hex[:8]}.jpg"
            tmp_path = os.path.join(UPLOADS_DIR, tmp_name)
            
            success = await _download_image(img_url, tmp_path)
            if success:
                # Process with FLUX to clean text/logos
                log.info(f"Applying FLUX processing to inline image {i+1}...")
                flux_path = await process_image_with_flux(tmp_path)
                
                final_path = flux_path if flux_path else tmp_path
                
                wp_media_id = await upload_image(final_path)
                if wp_media_id:
                    wp_url = await get_wp_media_url(wp_media_id)
                    if wp_url:
                        img_tag = f'<figure class="wp-block-image"><img src="{wp_url}" alt="Article image {i+1}"/></figure>'
                        final_content = final_content.replace(marker, img_tag)
                        log.info(f"Successfully replaced marker {marker} with FLUX-processed WP image.")
                
                # Cleanup
                for p in [tmp_path, flux_path]:
                    if p and os.path.exists(p):
                        try: os.remove(p)
                        except: pass
            
            if marker in final_content:
                final_content = final_content.replace(marker, '')
                
    return final_content

async def get_wp_media_url(media_id: int) -> str | None:
    url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/media/{media_id}"
    auth = (config.WP_USERNAME, config.WP_APP_PASSWORD)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, auth=auth)
            if resp.status_code == 200:
                return resp.json()["source_url"]
    except: pass
    return None

async def get_or_create_tag(tag_name: str) -> int | None:
    """
    Checks if a tag exists in WordPress. If yes, returns its ID.
    If not, creates the tag and returns the new ID.
    """
    if not tag_name: return None
    
    auth = (config.WP_USERNAME, config.WP_APP_PASSWORD)
    clean_tag = tag_name.strip()
    
    # 1. Search for existing tag
    search_url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/tags?search={clean_tag}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(search_url, auth=auth)
            if resp.status_code == 200:
                tags = resp.json()
                for t in tags:
                    if t["name"].lower() == clean_tag.lower():
                        return t["id"]
            
            # 2. If not found, create new tag
            create_url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/tags"
            resp = await client.post(create_url, auth=auth, json={"name": clean_tag})
            if resp.status_code == 201:
                new_id = resp.json()["id"]
                log.info(f"Created new tag in WordPress: {clean_tag} (ID: {new_id})")
                return new_id
    except Exception as e:
        log.error(f"Error resolving tag '{clean_tag}': {e}")
    return None

async def publish_post(title: str, content: str, category_id: int, featured_image_id: int = None, tags: list = None, seo_desc: str = None, inline_images: list = None) -> str | None:
    url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/posts"
    auth = (config.WP_USERNAME, config.WP_APP_PASSWORD)
    
    # Pre-processing
    processed_content = await process_content_markers(content, inline_images)
    recent = await get_recent_posts()
    final_content = apply_internal_linking(processed_content, recent)
    
    # Resolve Tags (names to IDs)
    tag_ids = []
    if tags:
        for t_name in tags:
            tid = await get_or_create_tag(t_name)
            if tid: tag_ids.append(tid)

    post_data = {
        "title": title,
        "content": final_content,
        "categories": [category_id],
        "tags": tag_ids, # Use the resolved IDs here
        "status": "publish",
        "excerpt": seo_desc if seo_desc else ""
    }
    
    if featured_image_id: 
        post_data["featured_media"] = featured_image_id
    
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

async def publish_article(title: str, body: str, category_id: int, image_path: str, source_url: str = None, tags: list = None, seo_desc: str = None, inline_images: list = None) -> str | None:
    log.info(f"Starting publication process for article: {title}")
    img_id = await upload_image(image_path)
    
    post_url = await publish_post(title, body, category_id, img_id, tags, seo_desc, inline_images)
    
    if img_id and image_path and os.path.exists(image_path):
        try: os.remove(image_path)
        except: pass
            
    return post_url
