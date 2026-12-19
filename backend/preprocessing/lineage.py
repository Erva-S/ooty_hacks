from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
class Lineage(BaseModel):
    model_config=ConfigDict(extra="forbid")
    source_id:str=Field(min_length=1)
    source_sha256:str=Field(pattern=r"^[a-f0-9]{64}$")
    origin:Literal["observed","synthetic"]
    partition:Literal["train","validation","test","development"]
    parent_ids:list[str]=Field(default_factory=list)
    transformation:str
def validate_export(rows:list[Lineage]):
    if not rows:raise ValueError("Empty export")
    if any(r.partition!="train" for r in rows):raise ValueError("Only training rows may be exported")
    if len({r.source_id for r in rows})!=len(rows):raise ValueError("Duplicate lineage identifiers")
