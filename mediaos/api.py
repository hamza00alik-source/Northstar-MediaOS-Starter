from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from uuid import UUID

from mediaos.models import Product, ProductionJob, StoryIdea
from mediaos.providers import (
    CostClass,
    ProviderBlocked,
    ProviderPolicy,
    assert_provider_allowed,
)

app = FastAPI(
    title="MediaOS",
    version="0.1.0",
    description="Independent AI media production control plane",
)

# In-memory stores are intentional for the first scaffold.
# Replace with persistent PostgreSQL storage in the next milestone.
products: dict[UUID, Product] = {}
stories: dict[UUID, StoryIdea] = {}
jobs: dict[UUID, ProductionJob] = {}


class ProviderCheck(BaseModel):
    cost: CostClass
    terms_reviewed: bool = False
    commercial_use_allowed: bool = False
    user_approved: bool = False


@app.get("/health")
def health():
    return {"status": "ok", "service": "mediaos", "version": "0.1.0"}


@app.post("/products", response_model=Product)
def create_product(product: Product):
    products[product.id] = product
    return product


@app.get("/products", response_model=list[Product])
def list_products():
    return list(products.values())


@app.post("/stories", response_model=StoryIdea)
def create_story(story: StoryIdea):
    if story.product_id not in products:
        raise HTTPException(status_code=404, detail="Product not found")
    stories[story.id] = story
    return story


@app.get("/stories", response_model=list[StoryIdea])
def list_stories():
    return list(stories.values())


@app.post("/jobs", response_model=ProductionJob)
def create_job(job: ProductionJob):
    if job.product_id not in products:
        raise HTTPException(status_code=404, detail="Product not found")
    jobs[job.id] = job
    return job


@app.get("/jobs", response_model=list[ProductionJob])
def list_jobs():
    return list(jobs.values())


@app.post("/providers/{provider_id}/check")
def check_provider(provider_id: str, policy: ProviderCheck):
    try:
        assert_provider_allowed(ProviderPolicy(**policy.model_dump()))
    except ProviderBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return {
        "provider_id": provider_id,
        "allowed": True,
        "message": "Policy checks passed; provider integration still requires implementation and testing.",
    }
