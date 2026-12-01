import os
from uuid import UUID
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from mediaos.models import Campaign, Product, ProductionJob, StoryDraft, StoryIdea
from mediaos.providers import CostClass, ProviderBlocked, ProviderPolicy, assert_provider_allowed
from mediaos.repository import Repository
from mediaos.story_engine import generate_distinct_stories

app = FastAPI(title="MediaOS", version="0.3.0",
              description="Independent AI media production control plane")
store = Repository(os.getenv("MEDIAOS_DB_PATH", "mediaos.db"))


class ProviderCheck(BaseModel):
    cost: CostClass
    terms_reviewed: bool = False
    commercial_use_allowed: bool = False
    user_approved: bool = False


class StoryGenerationRequest(BaseModel):
    product_id: UUID
    campaign_id: UUID | None = None
    count: int = Field(default=3, ge=1, le=12)
    duration_seconds: int = Field(default=25, ge=5, le=180)


@app.get("/health")
def health():
    return {"status": "ok", "service": "mediaos", "version": "0.3.0", "storage": "sqlite"}


@app.post("/products", response_model=Product)
def create_product(product: Product):
    return store.save("products", product)


@app.get("/products", response_model=list[Product])
def list_products():
    return store.list("products")


@app.post("/campaigns", response_model=Campaign)
def create_campaign(campaign: Campaign):
    if not store.exists("products", campaign.product_id):
        raise HTTPException(status_code=404, detail="Product not found")
    return store.save("campaigns", campaign)


@app.get("/campaigns", response_model=list[Campaign])
def list_campaigns():
    return store.list("campaigns")


@app.post("/stories", response_model=StoryIdea)
def create_story(story: StoryIdea):
    if not store.exists("products", story.product_id):
        raise HTTPException(status_code=404, detail="Product not found")
    if story.campaign_id and not store.exists("campaigns", story.campaign_id):
        raise HTTPException(status_code=404, detail="Campaign not found")
    return store.save("stories", story)


@app.get("/stories", response_model=list[StoryIdea])
def list_stories():
    return store.list("stories")


@app.post("/story-engine/generate", response_model=list[StoryDraft])
def generate_stories(request: StoryGenerationRequest):
    product = store.get("products", request.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if request.campaign_id:
        campaign = store.get("campaigns", request.campaign_id)
        if not campaign or campaign.product_id != product.id:
            raise HTTPException(status_code=404, detail="Campaign not found for this product")
    existing = [draft for draft in store.list("drafts") if draft.product_id == product.id]
    try:
        drafts = generate_distinct_stories(product, request.count, request.duration_seconds,
                                           existing, request.campaign_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    for draft in drafts:
        store.save("drafts", draft)
    return drafts


@app.get("/story-engine/drafts", response_model=list[StoryDraft])
def list_story_drafts(product_id: UUID | None = None):
    drafts = store.list("drafts")
    return [draft for draft in drafts if product_id is None or draft.product_id == product_id]


@app.post("/jobs", response_model=ProductionJob)
def create_job(job: ProductionJob):
    if not store.exists("products", job.product_id):
        raise HTTPException(status_code=404, detail="Product not found")
    return store.save("jobs", job)


@app.get("/jobs", response_model=list[ProductionJob])
def list_jobs():
    return store.list("jobs")


@app.post("/providers/{provider_id}/check")
def check_provider(provider_id: str, policy: ProviderCheck):
    try:
        assert_provider_allowed(ProviderPolicy(**policy.model_dump()))
    except ProviderBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return {"provider_id": provider_id, "allowed": True,
            "message": "Policy checks passed; provider integration still requires implementation and testing."}
