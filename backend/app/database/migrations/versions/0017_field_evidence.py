"""Extension 04: repair photos (encrypted, re-encoded without EXIF) and their checks / human review.

Additive only:
  evidence_photos  one row per photo: case, BEFORE / AFTER, who, when, the cleaned JPEG (encrypted), size,
                   SHA-256 of the upload, perceptual hash + crop hashes + 16x16 grey cells, time and GPS read
                   from the photo
  evidence_checks  one row per assessment of an AFTER photo: verdict, matched / suspicious / uncertain, the AI's
                   description, and the human review (PENDING / ACCEPTED / MORE_EVIDENCE / REJECTED / NOT_NEEDED)

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "evidence_photos",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("grievance_id", sa.String(20), sa.ForeignKey("grievances.grievance_id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("kind", sa.String(6), nullable=False),
        sa.Column("uploaded_by", sa.String(64), nullable=False),
        sa.Column("uploaded_at", TS, nullable=False),
        sa.Column("image_enc", sa.Text, nullable=False),
        sa.Column("width", sa.Integer, nullable=False),
        sa.Column("height", sa.Integer, nullable=False),
        sa.Column("upload_sha256", sa.String(64), nullable=False, index=True),
        sa.Column("dhash", sa.String(16), nullable=False, index=True),
        sa.Column("crop_hashes", JSONB, nullable=False, server_default="[]"),
        sa.Column("tiny", sa.String(512), nullable=False, server_default=""),     # 16x16 grey cells (hex)
        sa.Column("taken_at", TS, nullable=True),
        sa.Column("gps_lat", sa.Float, nullable=True),
        sa.Column("gps_lng", sa.Float, nullable=True),
        sa.Column("had_exif", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("unclear", JSONB, nullable=False, server_default="[]"),
        sa.CheckConstraint("kind IN ('BEFORE','AFTER')", name="ck_evidence_kind"),
    )
    op.create_table(
        "evidence_checks",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("grievance_id", sa.String(20), sa.ForeignKey("grievances.grievance_id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("after_photo_id", sa.BigInteger, sa.ForeignKey("evidence_photos.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("verdict", sa.String(12), nullable=False),
        sa.Column("matched", JSONB, nullable=False, server_default="[]"),
        sa.Column("suspicious", JSONB, nullable=False, server_default="[]"),
        sa.Column("uncertain", JSONB, nullable=False, server_default="[]"),
        sa.Column("ai", JSONB, nullable=True),
        sa.Column("review_status", sa.String(14), nullable=False),
        sa.Column("reviewed_by", sa.String(64), nullable=True),
        sa.Column("reviewed_at", TS, nullable=True),
        sa.Column("review_note", sa.Text, nullable=True),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("verdict IN ('PLAUSIBLE','NEEDS_REVIEW')", name="ck_evidence_verdict"),
        sa.CheckConstraint("review_status IN ('PENDING','ACCEPTED','MORE_EVIDENCE','REJECTED','NOT_NEEDED')",
                           name="ck_evidence_review"),
    )


def downgrade() -> None:
    op.drop_table("evidence_checks")
    op.drop_table("evidence_photos")
