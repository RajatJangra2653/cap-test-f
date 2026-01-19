# Copyright (c) Microsoft. All rights reserved.

from dataclasses import dataclass
from typing import Optional, List
from pydantic import BaseModel

###
# The data model used for this sample is based on the hotel data model from the Azure AI Search samples.
# When deploying a new index in Azure AI Search using the import wizard you can choose to deploy the 'hotel-samples'
# dataset, see here: https://learn.microsoft.com/en-us/azure/search/search-get-started-portal.
# This is the dataset used in this sample with some modifications.
# This model stores vector embeddings (1536 dimensions) for semantic search with Azure OpenAI.
###


@dataclass
class EmployeeHandbookModel(BaseModel):
    """
    Data model for employee handbook documents with vector embeddings for semantic search.
    Compatible with Azure Cognitive Search and AutoGen framework.
    """
    chunk_id: str
    parent_id: Optional[str] = None
    content: str
    title: str
    url: str
    filepath: str
    contentVector: Optional[List[float]] = None  # 1536 dimensions for OpenAI embeddings

    class Config:
        """Pydantic configuration"""
        arbitrary_types_allowed = True

    def to_search_doc(self) -> dict:
        """Convert model to Azure Search document format"""
        return {
            "id": self.chunk_id,
            "chunk_id": self.chunk_id,
            "parent_id": self.parent_id,
            "content": self.content,
            "title": self.title,
            "url": self.url,
            "filepath": self.filepath,
            "contentVector": self.contentVector,
        }

    @classmethod
    def from_search_doc(cls, doc: dict) -> "EmployeeHandbookModel":
        """Create model instance from Azure Search document"""
        return cls(
            chunk_id=doc.get("chunk_id"),
            parent_id=doc.get("parent_id"),
            content=doc.get("content"),
            title=doc.get("title"),
            url=doc.get("url"),
            filepath=doc.get("filepath"),
            contentVector=doc.get("contentVector"),
        )