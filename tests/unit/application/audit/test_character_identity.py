import pytest

from application.audit.evidence_models import CharacterRule, RuleSet
from application.audit.services.demo_novel import install_demo_novel
from application.audit.services.evidence_review_service import ReviewConflict, ReviewNotFound
from application.character.dtos.identity import MergeCharacters, RenameCharacter
from infrastructure.persistence.database.character_identity_store import CharacterIdentityStore
from infrastructure.persistence.database.connection import DatabaseConnection
from infrastructure.persistence.database.evidence_review_store import EvidenceReviewStore
from infrastructure.persistence.database.write_dispatch import sqlite_writes_bypass_queue


@pytest.fixture
def db(tmp_path):
    database = DatabaseConnection(str(tmp_path / "cast.db"))
    with sqlite_writes_bypass_queue():
        try:
            yield database
        finally:
            database.close_all()


def test_demo(db):
    assert install_demo_novel(db)["issues"]
    assert len(db.fetch_all("SELECT * FROM chapters")) == 3
    assert len(db.fetch_all("SELECT * FROM unified_character_relationships")) == 1
    assert len(db.fetch_all("SELECT * FROM foreshadows")) == 1
    with db.get_connection() as conn:
        conn.execute("UPDATE chapters SET content='保留修改' WHERE number=1")
    install_demo_novel(db)
    assert db.fetch_one("SELECT content FROM chapters WHERE number=1")["content"] == "保留修改"


def test_identity(db):
    with db.get_connection() as conn:
        for book in ("a", "b"):
            conn.execute("INSERT INTO novels(id,slug,title,author,target_chapters) VALUES (?,?,'书','作者',5)", (book, book))
        for key, book in [("one","a"), ("two","a"), ("three","b")]:
            conn.execute("INSERT INTO unified_characters(id,novel_id,name,description) VALUES (?,?,'林',?)", (key,book,key))
        conn.execute("INSERT INTO unified_character_relationships(id,character_id,target_id,target_name) VALUES ('link','two','one','林')")
        conn.execute("""INSERT INTO narrative_debts(id,novel_id,debt_type,description,planted_chapter,involved_entities)
            VALUES ('d','a','foreshadowing','铃',1,'["one"]')""")
        conn.execute("INSERT INTO memory_atoms(id,novel_id,entity_id) VALUES ('atom','a','one')")
    store = CharacterIdentityStore(db)
    rules = EvidenceReviewStore(db)
    rules.save_rules("a", RuleSet(profiles=[
        CharacterRule(id=i, character_id=i, name="林", aliases=["小林"], facts=[i]) for i in ("one","two")]))
    with pytest.raises(ReviewNotFound):
        store.preview("a","one","three")
    revision = store.preview("a","one",name="林明")["revision"]
    rename = RenameCharacter(request_id="r", revision=revision, name="林明", aliases=["明哥"])
    assert store.change("a","one",rename) == store.change("a","one",rename)
    with pytest.raises(ReviewConflict):
        store.change("a","one",rename.model_copy(update={"request_id":"stale"}))
    assert db.fetch_one("SELECT target_name FROM unified_character_relationships")["target_name"] == "林明"
    preview = store.preview("a","one","two")
    merge = MergeCharacters(request_id="m", revision=preview["revision"], source_id="one", target_id="two")
    with pytest.raises(ValueError):
        store.change("a","one",merge,merge=True)
    merge.choices = {c["field"]:"source" for c in preview["conflicts"]}
    store.change("a","one",merge,merge=True)
    assert store.get("a")["characters"][0]["description"] == "one"
    assert store.get("b")["characters"][0]["description"] == "three"
    profile, = rules.get_rules("a").profiles
    assert profile.character_id == "two"
    assert set(profile.facts) == {"one","two"}
    assert "林明" in profile.aliases
    assert db.fetch_one("SELECT entity_id FROM memory_atoms")["entity_id"] == "two"
    assert db.fetch_one("SELECT involved_entities FROM narrative_debts")["involved_entities"] == '["two"]'
    assert store.undo("a", "m") == store.undo("a", "m")
    assert len(rules.get_rules("a").profiles) == 2
    with db.get_connection() as conn:
        conn.execute("UPDATE unified_characters SET description='编辑过' WHERE id='one'")
    with pytest.raises(ReviewConflict):
        store.undo("a", "r")


def test_demo_reserved_id(db):
    with db.get_connection() as conn:
        conn.execute("INSERT INTO novels(id,slug,title,author,target_chapters) VALUES ('xuheng-demo','xuheng-demo','书','作者',2)")
    with pytest.raises(ValueError):
        install_demo_novel(db)
    assert not db.fetch_all("SELECT * FROM chapters")


def test_shared_alias_is_ambiguous():
    from application.audit.services.evidence_review_service import review_text
    rules = RuleSet(profiles=[
        CharacterRule(id=i, character_id=i, name="林", aliases=["小林"], forbidden_actions=["use_gun"])
        for i in ("one","two")])
    issues, uncertain = review_text("小林开枪。", rules)
    assert not issues
    assert len(uncertain) == 1 and uncertain[0]["entity_id"] is None
