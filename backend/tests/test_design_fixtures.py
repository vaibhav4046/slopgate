"""Fictional source pages with real, concrete copy for the design-engine tests and the visual proof.

Every page is invented for testing (no real company). They cover the shapes the engine has to lay out:
a product with a screenshot and steps, long-form prose, a dense feature list, a headline-only page,
sloppy generated markup hiding a few real sentences, a docs-style page with many sections, a non-English
page, a one-liner portfolio and a local business with a mailto link.
"""
import pytest

IMG = '<img src="https://ledgerly.example/shot.png" width="1280" height="800" alt="Ledgerly review queue showing matched and unmatched bank lines">'

FIXTURES: dict[str, tuple[str, str | None]] = {
    "ledgerly": ("""<!doctype html><html lang="en"><head><title>Ledgerly | Bank reconciliation</title></head><body>
<nav><a href="https://ledgerly.example/docs">Docs</a><a href="https://ledgerly.example/pricing">Pricing</a><a href="https://ledgerly.example/login">Sign in</a></nav>
<h1>Ledgerly matches bank lines to invoices</h1>
<p>Connect a bank feed and Ledgerly proposes a match for every line it can read.</p>""" + IMG + """
<h2>How it works</h2>
<p>Connect a bank feed or upload a statement file.</p>
<p>Ledgerly suggests an invoice for each line and shows why it chose it.</p>
<p>You approve or correct each suggestion in a review queue.</p>
<h2>Exports</h2>
<p>Approved matches export as a CSV that Xero imports without edits.</p>
<p>Every export keeps the original bank reference next to the invoice number.</p>
<h2>What it does not do</h2>
<p>It does not move money, and it never edits a bank statement.</p>
<a href="https://ledgerly.example/start">Get started</a>
</body></html>""", "https://ledgerly.example/"),
    "fieldnotes": ("""<html lang="en"><head><title>Fieldnotes</title></head><body>
<h1>Fieldnotes keeps interview notes searchable by the question you asked</h1>
<p>Researchers record an interview, tag each answer with the question it responds to, and later filter across every interview by that question instead of by date or by person.</p>
<h2>Why questions, not folders</h2>
<p>Folders force you to decide what a note is about before you know what the study will find. A question stays true even when the findings change, so a note filed under it can be found again whenever you ask the same thing in a new round of interviews.</p>
<p>Fieldnotes stores the recording timestamp with each answer, so a quote in your report always links back to the minute it was said and the sentence around it.</p>
<h2>Working with transcripts</h2>
<p>Paste a transcript from any tool, or type notes live during the call. Fieldnotes splits the text at each question mark you place and keeps the speaker labels you already use, so existing transcripts import without cleanup.</p>
<a href="https://fieldnotes.example/try">Try it with your own transcript</a>
<a href="https://fieldnotes.example/guide">Read the guide</a>
</body></html>""", "https://fieldnotes.example/"),
    "quillcli": ("""<html lang="en"><head><title>quill-cli</title></head><body>
<h1>quill-cli lints commit messages before you push</h1>
<p>One static binary that reads your git history and flags messages that break your team's format.</p>
<h2>Features</h2>
<p>Reads the conventional commit format.</p>
<p>Runs as a git hook in a few milliseconds.</p>
<p>Prints the exact line that failed.</p>
<p>Suggests a corrected subject line.</p>
<p>Works offline, with no account.</p>
<p>Reads its rules from one TOML file.</p>
<p>Exits with a non-zero code on failure.</p>
<h2>Install</h2>
<p>Download the binary for your platform from the releases page.</p>
<p>Put it on your PATH and run quill init in the repository.</p>
<p>Commit as usual; the hook checks each message.</p>
<a href="https://github.com/example/quill-cli">GitHub</a><a href="https://quill.example/docs">Documentation</a><a href="https://quill.example/changelog">Changelog</a>
</body></html>""", "https://quill.example/"),
    "kiln": ("""<html lang="en"><head><title>Kiln</title></head><body><h1>Kiln fires small batches of ceramic tiles</h1></body></html>""", None),
    "zenflow": ("""<!doctype html><html><head><title>ZenFlow</title><style>body{background:#0a0f1f;color:#fff;font-family:Inter,sans-serif}h1{background:linear-gradient(90deg,#a78bfa,#22d3ee);-webkit-background-clip:text;color:transparent}.card{padding:28px;border-radius:20px;box-shadow:0 0 30px #7c3aed33}</style></head><body>
<span class="pill">✨ Introducing ZenFlow 2.0</span>
<h1>Supercharge your sleep, unlock the future of work</h1>
<p>ZenFlow is the all-in-one platform that empowers night-shift nurses to seamlessly streamline everything.</p>
<p>It builds a sleep plan around a rotating shift pattern that you enter once.</p>
<p>Trusted by 10,000+ teams worldwide.</p>
<h2>Plan around your shifts</h2>
<p>Enter your shift rota and ZenFlow places sleep blocks in the gaps between shifts.</p>
<p>Each block moves when your rota changes, and nothing else on the plan moves with it.</p>
<p>Reminders arrive at the time you chose and never during a sleep block.</p>
<a href="#">Get started free</a><a class="btn" href="https://zenflow.example/plan">See the planner</a>
</body></html>""", "https://zenflow.example/"),
    "handbook": ("""<html lang="en"><head><title>Orchard Handbook</title></head><body>
<h1>The Orchard Handbook explains how to run a community fruit garden</h1>
<p>Written by volunteers who have managed shared orchards, for neighbours starting one.</p>
<h2>Choosing a site</h2><p>Pick ground that drains well and gets sun from mid morning.</p><p>Ask the landowner in writing before you plant.</p>
<h2>Planting</h2><p>Plant bare-root trees in winter while they are dormant.</p><p>Stake each young tree and mulch a circle around the trunk.</p><p>Water weekly through the first dry summer.</p>
<h2>Pruning</h2><p>Prune apples in late winter and plums in summer.</p><p>Remove dead wood first, then crossing branches.</p>
<h2>Sharing the harvest</h2><p>Agree a picking rota before the first fruit ripens.</p><p>Leave windfalls for wildlife at the edges.</p>
<h2>Keeping records</h2><p>Note planting dates and varieties on a shared sheet.</p><p>Photograph each tree every autumn.</p>
<a href="https://orchard.example/download">Download the handbook</a>
</body></html>""", "https://orchard.example/"),
    "hana": ("""<html lang="ja"><head><title>Hana Studio</title></head><body>
<h1>Hana Studioは小さな店の予約表を作ります</h1>
<p>美容室や整体院のために、電話と手書きの予約帳を一つの画面にまとめます。</p>
<h2>できること</h2>
<p>予約の変更はお客様が自分で行えます。</p>
<p>前日の朝に確認の連絡が自動で届きます。</p>
<p>休業日は一度の設定でカレンダーに反映されます。</p>
<a href="https://hana.example/contact">お問い合わせ</a>
</body></html>""", "https://hana.example/"),
    "marlow": ("""<html lang="en"><head><title>Marlow Reyes</title></head><body>
<h1>Marlow Reyes designs wayfinding for hospitals and libraries</h1>
<h2>Approach</h2>
<p>Every sign starts as a walk through the building with the people who work in it.</p>
<h2>Recent work</h2>
<p>A new signage system for a regional hospital's outpatient wing, drawn after watching patients get lost for a week.</p>
<h2>Contact</h2>
<p>Email is the quickest way to start a conversation about a building.</p>
<a href="mailto:hello@marlow.example">hello@marlow.example</a>
</body></html>""", "https://marlow.example/"),
    "ovenco": ("""<html lang="en"><head><title>Oven &amp; Co</title></head><body>
<h1>Oven and Co bakes sourdough in a wood-fired oven</h1>
<p>The bakery opens on Saturday mornings in the old chapel on Mill Lane.</p>
<h2>The bread</h2>
<p>Each loaf proves for a full day with a starter that is older than the bakery.</p>
<p>Flour comes from a mill ten miles away.</p>
<h2>Find us</h2>
<p>Order ahead by email and collect from the chapel door before the queue forms.</p>
<a href="mailto:orders@ovenco.example">Order by email</a>
</body></html>""", "https://ovenco.example/"),
}

SLOPPY = ("zenflow",)  # generated-looking markup: the before score must be far below the after score


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_fixture_is_well_formed_text(name):
    html, _ = FIXTURES[name]
    assert "<h1>" in html and len(html) > 60
