from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .models import Experiment, Message, Run


def save(session: Session, experiment: Experiment) -> Experiment:
    session.add(experiment)
    session.commit()
    return experiment


def get(session: Session, experiment_id: str) -> Experiment | None:
    return session.get(Experiment, experiment_id)


def list_page(
    session: Session,
    limit: int,
    offset: int,
    q: str = "",
    provider: str = "",
    model: str = "",
) -> tuple[list[Experiment], int]:
    query = select(Experiment)
    if q:
        query = query.where(
            or_(
                Experiment.name.icontains(q, autoescape=True),
                Experiment.messages.any(Message.content.icontains(q, autoescape=True)),
                Experiment.runs.any(Run.response.icontains(q, autoescape=True)),
            )
        )
    run_filters = []
    if provider:
        run_filters.append(Run.provider == provider)
    if model:
        run_filters.append(Run.model == model)
    if run_filters:
        query = query.where(Experiment.runs.any(and_(*run_filters)))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = (
        query.order_by(Experiment.created_at.desc(), Experiment.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(session.scalars(page)), total


def delete(session: Session, experiment: Experiment) -> None:
    session.delete(experiment)
    session.commit()
