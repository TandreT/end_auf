import os
import httpx
import re
from bs4 import BeautifulSoup
from config import config
from utils import log


async def upload_image(image_path: str) -> int | None:
    if not image_path or not isinstance(image_path, str) or not os.path.exists(image_path):
        log.warning(f"Image path is invalid or does not exist: {image_path}")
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
                    log.info(
                        f"Successfully uploaded image: {image_path} (ID: {media_id})"
                    )
                    return media_id
                else:
                    log.error(
                        f"Failed to upload image. Status: {resp.status_code}, Response: {resp.text}"
                    )
    except Exception as e:
        log.error(f"Error uploading image {image_path}: {e}")
    return None


async def get_recent_posts():
    url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/posts?per_page=15&status=publish"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                return [
                    {"title": p["title"]["rendered"], "link": p["link"]}
                    for p in resp.json()
                ]
            else:
                log.warning(f"Failed to fetch recent posts. Status: {resp.status_code}")
    except Exception as e:
        log.error(f"Error fetching recent posts: {e}")
    return []


async def resolve_tags(tag_names: list) -> list:
    """
    Converts a list of tag names to WordPress Tag IDs.
    Creates the tag if it doesn't exist.
    """
    if not tag_names:
        return []

    tag_ids = []
    auth = (config.WP_USERNAME, config.WP_APP_PASSWORD)
    base_url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/tags"

    # Process string if tags came as a single comma-separated string
    if isinstance(tag_names, str):
        tag_names = [t.strip() for t in tag_names.split(",")]

    async with httpx.AsyncClient(timeout=20.0) as client:
        for tag_name in tag_names:
            tag_name = tag_name.strip()
            if not tag_name:
                continue

            # 1. Search for existing tag
            try:
                search_url = f"{base_url}?search={tag_name}"
                resp = await client.get(search_url, auth=auth)
                if resp.status_code == 200:
                    existing_tags = resp.json()
                    # Check exact match to avoid partial matches
                    found = False
                    for et in existing_tags:
                        if et["name"].lower() == tag_name.lower():
                            tag_ids.append(et["id"])
                            found = True
                            break
                    if found:
                        continue
            except Exception as e:
                log.warning(f"Error searching for tag '{tag_name}': {e}")

            # 2. Create tag if not found
            try:
                create_resp = await client.post(
                    base_url, auth=auth, json={"name": tag_name}
                )
                if create_resp.status_code == 201:
                    new_tag_id = create_resp.json()["id"]
                    tag_ids.append(new_tag_id)
                    log.info(f"Created new WP tag: {tag_name} (ID: {new_tag_id})")
                else:
                    log.warning(
                        f"Failed to create tag '{tag_name}'. Status: {create_resp.status_code}"
                    )
            except Exception as e:
                log.error(f"Error creating tag '{tag_name}': {e}")

    return tag_ids


def apply_internal_linking(html_content: str, recent_posts: list) -> str:
    if not recent_posts:
        return html_content

    try:
        soup = BeautifulSoup(html_content, "html.parser")
    except Exception as e:
        log.error(f"BeautifulSoup parsing failed in internal linking: {e}")
        return html_content

    linked_count = 0
    # Sort posts by title length to match longer/more specific keywords first
    sorted_posts = sorted(recent_posts, key=lambda x: len(x["title"]), reverse=True)

    for post in sorted_posts:
        if linked_count >= 2:
            break

        # Extract a meaningful keyword (word > 6 chars)
        keywords = [w.strip(',.!:;"') for w in post["title"].split() if len(w) > 6]
        if not keywords:
            continue

        kw = keywords[0]
        pattern = re.compile(r"\b(" + re.escape(kw) + r")\b", re.IGNORECASE)

        for text_node in soup.find_all(string=True):
            # Skip if it's inside a tag where we don't want links
            if text_node.parent.name in [
                "a",
                "script",
                "style",
                "h1",
                "h2",
                "h3",
                "img",
                "button",
                "nav",
            ]:
                continue

            if pattern.search(text_node):
                new_html = pattern.sub(
                    f'<a href="{post["link"]}">\\1</a>', str(text_node), count=1
                )
                new_soup = BeautifulSoup(new_html, "html.parser")
                text_node.replace_with(new_soup)

                linked_count += 1
                log.info(f"Applied internal link for keyword: '{kw}'")
                break

    return str(soup)


def process_content_markers(content: str) -> str:
    """
    Handles [[IMG_SRC:...]] markers in the content and basic formatting.
    Note: Inline images are already converted to <img> tags in main.py,
    this is a safety cleanup for any leftover markers.
    """
    clean_content = re.sub(r"\[\[IMG_SRC:[^\]]+\]\]", "", content)
    clean_content = re.sub(r"\[\[IMG_\d+\]\]", "", clean_content) # Backward compatibility
    clean_content = re.sub(r"\n\s*\n", "\n\n", clean_content)

    # Basic paragraph wrapping if AI didn't return HTML
    if "<p>" not in clean_content and "<h" not in clean_content:
        paragraphs = [
            f"<p>{p.strip()}</p>" for p in clean_content.split("\n\n") if p.strip()
        ]
        clean_content = "\n".join(paragraphs)

    return clean_content.strip()


async def publish_post(
    title: str,
    content: str,
    category_id: int,
    featured_image_id: int = None,
    tags: list = None,
    seo_desc: str = None,
) -> str | None:
    url = f"{config.WORDPRESS_URL}/wp-json/wp/v2/posts"
    auth = (config.WP_USERNAME, config.WP_APP_PASSWORD)

    processed_content = process_content_markers(content)
    recent = await get_recent_posts()
    final_content = apply_internal_linking(processed_content, recent)

    # Generate tag IDs
    tag_ids = await resolve_tags(tags)

    post_data = {
        "title": title,
        "content": final_content,
        "categories": [category_id],
        "status": "publish",
        "excerpt": seo_desc if seo_desc else "",
    }

    if featured_image_id:
        post_data["featured_media"] = featured_image_id

    if tag_ids:
        post_data["tags"] = tag_ids

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, auth=auth, json=post_data)
            if resp.status_code == 201:
                post_url = resp.json()["link"]
                log.info(f"Successfully published post: {title} -> {post_url}")
                return post_url
            else:
                log.error(
                    f"Failed to publish post. Status: {resp.status_code}, Response: {resp.text}"
                )
    except Exception as e:
        log.error(f"Error publishing post {title}: {e}")
    return None


async def publish_article(
    title: str,
    body: str,
    category_id: int,
    image_path: str,
    source_url: str = None,
    tags: list = None,
    seo_desc: str = None,
) -> str | None:
    log.info(f"Starting publication process for article: {title}")
    
    # Append source URL to body if provided
    if source_url:
        body += f'\n\n<p><em>Source: <a href="{source_url}" target="_blank" rel="noopener nofollow">Original Article</a></em></p>'
        
    img_id = await upload_image(image_path)
    if not img_id:
        log.warning(f"Proceeding with publication without featured image for: {title}")

    post_url = await publish_post(title, body, category_id, img_id, tags, seo_desc)

    # Keep the local image so it remains visible in the Review Queue/Analytics
    # if img_id and image_path and os.path.exists(image_path):
    #     try:
    #         os.remove(image_path)
    #         log.info(f"Cleaned up local image: {image_path}")
    #     except Exception as e:
    #         log.warning(f"Failed to delete local image {image_path}: {e}")

    return post_url
