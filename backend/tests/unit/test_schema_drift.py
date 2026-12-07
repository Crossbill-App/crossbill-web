"""The schema drift check reports every difference between two schema snapshots."""

from scripts.check_schema_drift import drift_problems

CHAPTERS = {
    "table chapters": "",
    "column chapters.id": "integer NOT NULL",
    "column chapters.start_offset": "integer",
    "constraint chapters.chapters_pkey": "PRIMARY KEY (id)",
    "index chapters.ix_chapters_start_offset": (
        "CREATE INDEX ix_chapters_start_offset ON public.chapters USING btree (start_offset)"
    ),
}
PAIRED = "constraint chapters.ck_chapters_offsets_paired"


def test_identical_schemas_have_no_problems() -> None:
    assert drift_problems(CHAPTERS, dict(CHAPTERS), known_drift={}) == []


def test_a_check_constraint_only_the_orm_declares_is_a_problem() -> None:
    orm = {**CHAPTERS, PAIRED: "CHECK ((start_offset IS NULL) = (end_offset IS NULL))"}

    problems = drift_problems(CHAPTERS, orm, known_drift={})

    assert len(problems) == 1
    assert PAIRED in problems[0]
    assert "only in the ORM" in problems[0]


def test_an_object_only_the_migrations_create_is_a_problem() -> None:
    orm = {k: v for k, v in CHAPTERS.items() if not k.startswith("index ")}

    problems = drift_problems(CHAPTERS, orm, known_drift={})

    assert len(problems) == 1
    assert "index chapters.ix_chapters_start_offset" in problems[0]
    assert "only in the migrations" in problems[0]


def test_a_changed_definition_shows_both_sides() -> None:
    orm = {**CHAPTERS, "column chapters.start_offset": "integer NOT NULL DEFAULT 0"}

    problems = drift_problems(CHAPTERS, orm, known_drift={})

    assert len(problems) == 1
    assert "column chapters.start_offset" in problems[0]
    assert "migrations: integer\n" in problems[0]
    assert "ORM:        integer NOT NULL DEFAULT 0" in problems[0]


def test_known_drift_is_not_a_problem() -> None:
    orm = {**CHAPTERS, PAIRED: "CHECK (true)"}

    assert drift_problems(CHAPTERS, orm, known_drift={PAIRED: (None, "CHECK (true)")}) == []


def test_known_drift_excuses_only_the_recorded_definitions() -> None:
    orm = {**CHAPTERS, PAIRED: "CHECK (false)"}

    problems = drift_problems(CHAPTERS, orm, known_drift={PAIRED: (None, "CHECK (true)")})

    assert len(problems) == 1
    assert PAIRED in problems[0]
    assert "CHECK (false)" in problems[0]
    assert "not in the way KNOWN_DRIFT records" in problems[0]


def test_a_known_drift_entry_that_no_longer_differs_is_a_problem() -> None:
    problems = drift_problems(
        CHAPTERS, dict(CHAPTERS), known_drift={PAIRED: (None, "CHECK (true)")}
    )

    assert len(problems) == 1
    assert PAIRED in problems[0]
    assert "KNOWN_DRIFT" in problems[0]
