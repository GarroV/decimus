"""Accept unreviewed field inspections after 72 hours, without sending messages."""

import asyncio
import logging
from functools import partial

from src.db import accept, queries, review_deadline
from src.db.errors import AcceptError
from src.db.job_lock import REVIEW_DEADLINE_LOCK_KEY, job_lock
from src.db.reach import own_reach
from src.db.space import SYSTEM_SPACE, acting_space
from src.report import letters, plan_terms

logger = logging.getLogger(__name__)
CHECK_EVERY_SEC = 60


def run_once() -> int:
    accepted = 0
    with job_lock(REVIEW_DEADLINE_LOCK_KEY, what="review deadline") as got:
        if not got:
            return 0
        for ident, tenant in review_deadline.due():
            try:
                reach = own_reach(tenant)
                terms = plan_terms.provider(
                    partial(queries.get_inspection, reach=reach, include_on_review=True),
                    papers=letters.sources(),
                )
                accept.accept_inspection(
                    ident,
                    tenant=tenant,
                    actor="system:review-deadline",
                    terms=terms,
                    require_review_deadline=True,
                )
                accepted += 1
            except AcceptError as exc:
                if exc.code not in {"accept_already", "accept_rejected", "accept_not_due"}:
                    logger.exception("Review deadline: inspection %s not accepted", ident)
            except Exception:
                logger.exception("Review deadline: inspection %s failed", ident)
    return accepted


async def run_forever() -> None:
    with acting_space(SYSTEM_SPACE):
        while True:
            try:
                count = await asyncio.to_thread(run_once)
                if count:
                    logger.info("Review deadline: accepted %s inspections", count)
            except Exception:
                logger.exception("Review deadline: pass failed; retry in 60 seconds")
            await asyncio.sleep(CHECK_EVERY_SEC)
