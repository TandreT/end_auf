import os
import re
import mimetypes
import httpx  # type: ignore
from bs4 import BeautifulSoup  # type: ignore
from config import config  # type: ignore
from utils import log  # type: ignore
from typing import Optional, List, Dict, Any

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _auth() -> tuple[str, str]:
    """Return (username, app_password) tuple for Basic Auth, stripped of spaces."""
    return (config.WP_USERNAME.strip(), config.WP_APP_PASSWORD.strip())

def _api(path: str) -> str:
    """Build a full WP REST API URL."""
    base_url = config.WORDPRESS_URL.strip().rstrip('/')
    full_url = f"{base_url}/wp-json/wp/v2/{path.lstrip('/')}"
    return full_url


# ---------------------------------------------------------------------------
# Internal linking & content helpers (unchanged logic, kept for compatibility)
# ---------------------------------------------------------------------------

async def get_recent_posts() -> List[Dict[str, str]]:
    url = _api("posts?per_page=15&status=publish")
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


def apply_internal_linking(html_content: str, recent_posts: Optional[List[Dict[str, str]]]) -> str:
    if not recent_posts:
        return html_content
    content = html_content
    # The user's provided snippet was syntactically incorrect.
    # The instruction was to fix type comparison and list conversion warnings for better IDE compatibility.
    # The original line `linked_count: int = 0` is already type-hinted.
    # The user's snippet included `print(f"Found {len(candidates)} candidates. Picking the first one.")`
    # and `candidate = candidates[0]` which refers to an undefined variable `candidates`.
    # It also had a stray `= 0` on a new line.
    # To maintain syntactic correctness as per instructions, and since the original line
    # `linked_count: int = 0` is already well-typed, it is retained.
    # The other lines from the snippet are not incorporated as they are syntactically incorrect
    # and refer to undefined variables, which would break the code.
    linked_count: int = 0
    # Sort posts by title length to match longer/more specific keywords first
    sorted_posts = sorted(recent_posts, key=lambda x: len(x["title"]), reverse=True)
    
    for post in sorted_posts:
        if int(linked_count) >= 2: break
        keywords = [w.strip(",.!:;\"") for w in post["title"].split() if len(w) > 6]
        if not keywords:
            continue

        kw = keywords[0]
        pattern = re.compile(r'\b(' + re.escape(kw) + r')\b', re.IGNORECASE)
        str_link = str(post["link"])

        if f'href="{str_link}"' not in str(content):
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


def process_content_markers(content: str, image_url: Optional[str] = None) -> str:
    clean_content = re.sub(r'\[\[IMG_\d+\]\]', '', content)
    clean_content = re.sub(r'\n\s*\n', '\n\n', clean_content)
    return clean_content.strip()


def _body_to_html(body: str) -> str:
    """Convert plain text / markdown-ish body to simple HTML paragraphs."""
    # If the body already looks like HTML, return as-is
    if body.strip().startswith("<"):
        return body

    paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
    html_parts = []
    for p in paragraphs:
        # Basic markdown heading support
        if p.startswith("# "):
            html_parts.append(f"<h2>{p.replace('# ', '', 1).strip()}</h2>")
        elif p.startswith("## "):
            html_parts.append(f"<h3>{p.replace('## ', '', 1).strip()}</h3>")
        else:
            # Convert single newlines within a paragraph to <br>
            p_html = p.replace("\n", "<br>")
            # Bold **text**
            p_html = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', p_html)
            # Italic *text*
            p_html = re.sub(r'\*(.+?)\*', r'<em>\1</em>', p_html)
            html_parts.append(f"<p>{p_html}</p>")
    return "\n".join(html_parts)


# ---------------------------------------------------------------------------
# REST API: Upload image
# ---------------------------------------------------------------------------

async def _upload_image_via_api(image_path: str) -> Optional[int]:
    """Upload a local image to WP Media Library via REST API. Returns media ID."""
    if not image_path or not os.path.exists(image_path):
        return None

    filename = os.path.basename(image_path)
    mime_type, _ = mimetypes.guess_type(image_path)
    mime_type = mime_type or "image/jpeg"

    url = _api("media")
    try:
        with open(image_path, "rb") as f:
            image_data = f.read()

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                url,
                auth=_auth(),
                content=image_data,
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "Content-Type": mime_type,
                },
            )
            if resp.status_code in (200, 201):
                media_id = resp.json().get("id")
                log.info(f"Image uploaded to WP Media Library. ID: {media_id}")
                return media_id
            else:
                log.error(f"Image upload failed. Status: {resp.status_code} | {resp.text[:300]}")
                if resp.status_code == 401:
                    log.error("Check if your user has permission to upload media.")
                return None
    except Exception as e:
        log.error(f"Image upload exception: {e}")
        return None


# ---------------------------------------------------------------------------
# REST API: Get or create category / tags
# ---------------------------------------------------------------------------

async def _get_or_create_term(taxonomy: str, name: str) -> Optional[int]:
    """Find a WP term by name, creating it if it doesn't exist. Returns term ID."""
    ep = "categories" if taxonomy == "category" else "tags"
    url = _api(ep)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Search for term by name
            resp = await client.get(url, auth=_auth(), params={"search": name, "per_page": 5})
            if resp.status_code == 200:
                for term in resp.json():
                    if term["name"].lower() == name.lower():
                        return term["id"]

            # Create if not found
            resp2 = await client.post(url, auth=_auth(), json={"name": name})
            if resp2.status_code in (200, 201):
                term_id = resp2.json().get("id")
                log.info(f"Created new {taxonomy}: '{name}' (ID: {term_id})")
                return term_id
            else:
                log.warning(f"Could not create {taxonomy} '{name}': {resp2.text[:200]}")
    except Exception as e:
        log.error(f"Term lookup/create error: {e}")
    return None


# ---------------------------------------------------------------------------
# Main publish function (REST API)
# ---------------------------------------------------------------------------

async def publish_article(
    title: str,
    body: str,
    category_id: int,
    image_path: str,
    source_url: Optional[str] = None,
    tags: Optional[List[int]] = None,
    seo_desc: Optional[str] = None,
) -> Optional[str]:
    log.info(f"Starting REST API publication for: {title}")

    # 1. Pre-process content
    processed_body = process_content_markers(body)
    recent = await get_recent_posts()
    linked_body = apply_internal_linking(processed_body, recent)
    html_body = _body_to_html(linked_body)

    # Append source attribution if available
    if source_url:
        html_body += f'\n\n<p><small>Source: <a href="{source_url}" target="_blank" rel="nofollow">{source_url}</a></small></p>'

    # 2. Upload featured image
    featured_media_id: Optional[int] = None
    if image_path:
        featured_media_id = await _upload_image_via_api(image_path)
        # Cleanup local file
        if os.path.exists(image_path):
            try:
                os.remove(image_path)
                log.info(f"Cleaned up local image: {image_path}")
            except Exception as e:
                log.warning(f"Could not delete local image: {e}")

    # 3. Resolve category
    #    category_id here can be an int ID, a numeric string ID, or a Name.
    category_ids: List[int] = []
    
    # Normalize category_id
    final_cid: Optional[int] = None
    
    if isinstance(category_id, int):
        final_cid = category_id
    elif isinstance(category_id, str):
        if category_id.isdigit():
            final_cid = int(category_id)
        else:
            # It's a name, find or create it
            final_cid = await _get_or_create_term("category", category_id)

    if final_cid and final_cid > 0:
        category_ids = [final_cid]
    else:
        # Default fallback: Uncategorized (ID=1)
        category_ids = [1]

    # 4. Resolve tags
    tag_ids: List[int] = []
    if tags:
        for t in tags:
            if isinstance(t, int):
                tag_ids.append(t)
            elif isinstance(t, str):
                tid = await _get_or_create_term("post_tag", t)
                if tid:
                    tag_ids.append(tid)

    # 5. Build payload
    payload: Dict[str, Any] = {
        "title":      title,
        "content":    html_body,
        "status":     "publish",
        "categories": category_ids,
    }
    if featured_media_id:
        payload["featured_media"] = featured_media_id
    if tag_ids:
        payload["tags"] = tag_ids
    if seo_desc:
        payload["excerpt"] = seo_desc

    # 6. Create the post
    url = _api("posts")
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, auth=_auth(), json=payload)

            if resp.status_code in (200, 201):
                data = resp.json()
                post_url: str = data.get("link", "")
                post_id: int = data.get("id", 0)
                log.info(f"Post published via REST API! ID={post_id} URL={post_url}")
                return post_url
            else:
                error_msg = f"REST API post creation failed. Status: {resp.status_code}"
                try:
                    error_data = resp.json()
                    error_msg += f" | Code: {error_data.get('code')} | Message: {error_data.get('message')}"
                    if resp.status_code == 401:
                        error_msg += " (CRITICAL: Check your WordPress Application Password. It must be a 24-character string like 'xxxx xxxx xxxx xxxx')"
                except:
                    error_msg += f" | Raw: {resp.text[:200]}"
                log.error(error_msg)
                return None

    except Exception as e:
        log.error(f"REST API publish exception: {e}")
        return None
