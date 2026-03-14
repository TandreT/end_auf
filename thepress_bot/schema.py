from pydantic import BaseModel, Field, HttpUrl
from typing import List, Optional
from datetime import datetime

class ArticleState(BaseModel):
    """Represents the current lifecycle state of an article in the pipeline."""
    status: str = Field(default="scraped", description="scraped, rewritten, failed_rewrite, ready, failed_image, published")
    added_at: str = Field(default_factory=lambda: datetime.now().isoformat())

class RawArticle(BaseModel):
    """Data structure for an article just scraped from the web."""
    title: str
    body: str
    source_url: str
    topic_name: str
    category_id: int
    featured_image_url: Optional[str] = None
    
class FormattedArticle(BaseModel):
    """Data structure for an article processed by the AI Rewriter."""
    new_title: str
    new_body: str
    seo_desc: str = ""
    tags: List[str] = Field(default_factory=list)

class PipelineContext(BaseModel):
    """The master object moving through the state machine."""
    id: str
    raw: RawArticle
    formatted: Optional[FormattedArticle] = None
    local_image_path: str = ""
    state: ArticleState = Field(default_factory=ArticleState)
    ai_tool_used: str = "unknown"
