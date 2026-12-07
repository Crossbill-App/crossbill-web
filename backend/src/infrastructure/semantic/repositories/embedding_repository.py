"""Repository for content embeddings (upsert / get_state / delete_for)."""

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from src.application.semantic.content_type import ContentType
from src.application.semantic.protocols.embedding_repository import EmbeddingState, EmbeddingWrite
from src.infrastructure.common.sql import is_postgres
from src.infrastructure.semantic.orm.embedding_model import CONTENT_KEYS
from src.infrastructure.semantic.orm.embedding_model import Embedding as EmbeddingORM


class EmbeddingRepository:
    """Upsert-style store for content embeddings, keyed by each content type's own column."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def upsert_many(self, records: list[EmbeddingWrite]) -> None:
        if not records:
            return
        for content_type in ContentType:
            of_type = [record for record in records if record.content_type is content_type]
            if of_type:
                await self._upsert(content_type, of_type)
        await self.db.commit()

    async def _upsert(self, content_type: ContentType, records: list[EmbeddingWrite]) -> None:
        key = CONTENT_KEYS[content_type]
        values = [
            {
                key.key: record.content_id,
                "user_id": record.user_id,
                "book_id": record.book_id,
                "embedding": record.embedding,
                "model_name": record.model_name,
                "model_version": record.model_version,
                "content_hash": record.content_hash,
            }
            for record in records
        ]

        insert = pg_insert if is_postgres(self.db) else sqlite_insert
        stmt = insert(EmbeddingORM).values(values)
        stmt = stmt.on_conflict_do_update(
            index_elements=[key.key],
            index_where=key.is_not(None),
            # Read from the rejected row rather than from a captured record:
            # one statement carries many rows, so each takes its own values.
            set_={
                "user_id": stmt.excluded.user_id,
                "book_id": stmt.excluded.book_id,
                "embedding": stmt.excluded.embedding,
                "model_name": stmt.excluded.model_name,
                "model_version": stmt.excluded.model_version,
                "content_hash": stmt.excluded.content_hash,
                "updated_at": func.now(),
            },
        )
        await self.db.execute(stmt)

    async def get_states(
        self, content_type: ContentType, content_ids: list[int]
    ) -> dict[int, EmbeddingState]:
        if not content_ids:
            return {}
        key = CONTENT_KEYS[content_type]
        stmt = select(
            key.label("content_id"),
            EmbeddingORM.content_hash,
            EmbeddingORM.model_name,
            EmbeddingORM.model_version,
        ).where(key.in_(content_ids))
        rows = (await self.db.execute(stmt)).all()
        return {
            row.content_id: EmbeddingState(
                content_hash=row.content_hash,
                model_name=row.model_name,
                model_version=row.model_version,
            )
            for row in rows
        }

    async def delete_for(self, content_type: ContentType, content_ids: list[int]) -> None:
        if not content_ids:
            return
        stmt = delete(EmbeddingORM).where(CONTENT_KEYS[content_type].in_(content_ids))
        await self.db.execute(stmt)
        await self.db.commit()
