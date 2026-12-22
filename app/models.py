from dataclasses import dataclass, field


@dataclass(slots=True)
class KnowledgeCard:
    title: str
    description: str
    subtitle: str | None = None
    url: str | None = None
    image_url: str | None = None


@dataclass(slots=True)
class SearchResult:
    title: str
    url: str
    snippet: str
    display_link: str = ""
    image_url: str | None = None
    date: str | None = None


@dataclass(slots=True)
class ImageResult:
    title: str
    image_url: str
    thumbnail_url: str | None = None
    source_url: str | None = None
    source_name: str | None = None
    width: int | None = None
    height: int | None = None


@dataclass(slots=True)
class SearchResponse:
    query: str
    provider: str
    mode: str = "web"  # "web" or "image"
    knowledge: KnowledgeCard | None = None
    results: list[SearchResult] = field(default_factory=list)
    images: list[ImageResult] = field(default_factory=list)
    summary: str | None = None
    summary_title: str | None = None
    summary_image_url: str | None = None
    summary_source_url: str | None = None
