import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, computed_field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .models import PromptTemplate
from .schemas import Identifier

VARIABLE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


class TemplateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Identifier
    category: str = Field(min_length=1, max_length=80)
    system_prompt: str = Field(default="", max_length=8000)
    user_prompt: str = Field(min_length=1, max_length=8000)


class TemplateRead(TemplateInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    builtin: bool

    @computed_field
    @property
    def variables(self) -> list[str]:
        return sorted(
            set(
                VARIABLE.findall(self.system_prompt)
                + VARIABLE.findall(self.user_prompt)
            )
        )


def build_router(open_session) -> APIRouter:
    router = APIRouter(prefix="/api/v1/templates")
    SessionDependency = Annotated[Session, Depends(open_session)]

    def lookup(session: Session, template_id: int) -> PromptTemplate:
        template = session.get(PromptTemplate, template_id)
        if template is None:
            raise HTTPException(404, "Template not found.")
        return template

    @router.get("")
    def list_templates(
        session: SessionDependency, q: Annotated[str, Query(max_length=120)] = ""
    ) -> list[TemplateRead]:
        query = select(PromptTemplate).order_by(
            PromptTemplate.builtin.desc(), PromptTemplate.name
        )
        if q:
            query = query.where(
                or_(
                    PromptTemplate.name.icontains(q, autoescape=True),
                    PromptTemplate.category.icontains(q, autoescape=True),
                )
            )
        return [TemplateRead.model_validate(row) for row in session.scalars(query)]

    @router.post("", status_code=201)
    def create(payload: TemplateInput, session: SessionDependency) -> TemplateRead:
        template = PromptTemplate(**payload.model_dump(), builtin=False)
        session.add(template)
        session.commit()
        return TemplateRead.model_validate(template)

    @router.put("/{template_id}")
    def update(
        template_id: int, payload: TemplateInput, session: SessionDependency
    ) -> TemplateRead:
        template = lookup(session, template_id)
        if template.builtin:
            raise HTTPException(409, "Duplicate this built-in template to edit it.")
        for field, value in payload.model_dump().items():
            setattr(template, field, value)
        session.commit()
        return TemplateRead.model_validate(template)

    @router.delete("/{template_id}", status_code=204)
    def delete(template_id: int, session: SessionDependency) -> Response:
        template = lookup(session, template_id)
        if template.builtin:
            raise HTTPException(409, "Built-in templates cannot be deleted.")
        session.delete(template)
        session.commit()
        return Response(status_code=204)

    return router
