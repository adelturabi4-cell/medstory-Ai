from abc import ABC, abstractmethod

class ReportExtractionAdapter(ABC):
    @abstractmethod
    async def extract(self, file_path: str, language: str = 'en'):
        raise NotImplementedError

class VerifiedFactsAdapter(ABC):
    @abstractmethod
    async def verify(self, extracted: dict):
        raise NotImplementedError

class StorytellingAdapter(ABC):
    @abstractmethod
    async def create_story(self, approved_facts: list[dict], language: str = 'en'):
        raise NotImplementedError

class MultimediaRenderingAdapter(ABC):
    @abstractmethod
    async def render(self, story: dict):
        raise NotImplementedError
