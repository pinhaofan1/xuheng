"""Idempotently install the bundled local writing and review example."""
from application.audit.evidence_models import CharacterRule, RuleSet
from application.audit.services.evidence_review_service import EvidenceReviewService
from infrastructure.persistence.database.connection import DatabaseConnection
from infrastructure.persistence.database.evidence_review_store import EvidenceReviewStore
from infrastructure.persistence.database.write_dispatch import sqlite_writes_bypass_queue

DEMO_NOVEL_ID = "xuheng-demo"
DEMO_CONTENT = (
    (1, "渡口", "暮色落在渡口。\n\n林烬释放火球，照亮了岸边的石阶。沈澜施展水系法术，将小船推离浅滩。\n\n两人隔着水面相望，谁也没有说话。"),
    (2, "潮声里的枪响", "🌊潮水漫过石阶，林烬站在岸边。\n\n林烬释放火球，沈澜施展水系法术。\n\n沈澜释放火球，照亮了远处的船帆。\n\n沈澜开枪，枪声惊起了芦苇里的水鸟。\n\n如果林烬施展水系法术，也许能让船停下来。\n\n沈澜没有释放火球，他只是看向了水面。"),
    (3, "铜铃的来处", "沈澜把一枚铜铃放在船头。林烬认出了铃底的刻痕，那是渡口失踪的守夜人留下的记号。\n\n“第二声枪响之前，他还在岸边。”沈澜说。林烬望向芦苇深处，那里正传来第三声铃响。"),
)


def install_demo_novel(db: DatabaseConnection) -> dict:
    """Add missing demo records and rules without modifying author data."""
    with sqlite_writes_bypass_queue():
        owner = db.fetch_one("SELECT id,slug,author FROM novels WHERE id=? OR slug=?",
                             (DEMO_NOVEL_ID, DEMO_NOVEL_ID))
        if owner and (owner["id"], owner["slug"], owner["author"]) != (DEMO_NOVEL_ID, DEMO_NOVEL_ID, "叙衡示例"):
            raise ValueError("示例标识已被其他作品使用，未修改作品")
        with db.transaction() as tx:
            tx.execute(
                """INSERT OR IGNORE INTO novels(id, slug, title, author, target_chapters, premise)
                VALUES (?, ?, '潮汐与余烬 · 审校示例', '叙衡示例', 3,
                '林烬仅会火系，沈澜仅会水系。用明确设定与原文证据核对行为。')""",
                (DEMO_NOVEL_ID, DEMO_NOVEL_ID),
            )
            if not owner:
                for key, name, description in (("lin-jin", "林烬", "守渡人，只会火系法术。"),
                                               ("shen-lan", "沈澜", "船夫，只会水系法术，不可使用枪械。")):
                    tx.execute("INSERT OR IGNORE INTO unified_characters(id,novel_id,name,description) VALUES (?,?,?,?)",
                               ("xuheng-demo-" + key, DEMO_NOVEL_ID, name, description))
                tx.execute("""INSERT OR IGNORE INTO unified_character_relationships
                    (id,character_id,target_id,target_name,relation)
                    VALUES ('xuheng-demo-link','xuheng-demo-lin-jin','xuheng-demo-shen-lan','沈澜','同行')""")
                tx.execute("""INSERT OR IGNORE INTO foreshadows
                    (id,novel_id,description,planted_chapter,due_chapter)
                    VALUES ('xuheng-demo-reed',?,'芦苇里的水鸟是被枪声惊起，还是有人藏在岸边？',2,3)""",
                    (DEMO_NOVEL_ID,))
            for number, title, content in DEMO_CONTENT:
                tx.execute(
                    """INSERT OR IGNORE INTO chapters(id, novel_id, number, title, content, outline, status)
                    VALUES (?, ?, ?, ?, ?, '', 'draft')""",
                    (f"{DEMO_NOVEL_ID}-ch{number}", DEMO_NOVEL_ID, number, title, content),
                )
        service = EvidenceReviewService(EvidenceReviewStore(db))
        if not service.get_rules(DEMO_NOVEL_ID).revision:
            service.save_rules(
                DEMO_NOVEL_ID,
                RuleSet(profiles=[
                    CharacterRule(id="lin-jin", character_id="xuheng-demo-lin-jin" if not owner else None, name="林烬", aliases=["阿烬"], allowed_magic=["火系"]),
                    CharacterRule(id="shen-lan", character_id="xuheng-demo-shen-lan" if not owner else None, name="沈澜", aliases=["阿澜"], allowed_magic=["水系"], forbidden_actions=["use_gun"]),
                ]),
            )
        return service.review(DEMO_NOVEL_ID, 2)
