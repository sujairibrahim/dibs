"""Claim-detection patterns, mined from ~8,900 comments in 6 repos' beginner issues.

Each rule is (category, strength, regex). Rules run on normalised text (see ``normalise``):
lower case, straight quotes, no quoted replies, code blocks or URLs, inline code replaced with
the word ``item`` and @mentions with ``@user``. The research notes and the evaluation live in
``research/``; the README summarises them.
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------- normalisation

_CODE_BLOCK = re.compile(r"```.*?```", re.DOTALL)
_QUOTE_LINE = re.compile(r"^\s*>.*$", re.MULTILINE)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_URL = re.compile(r"https?://\S+")
_MENTION = re.compile(r"@([A-Za-z0-9][A-Za-z0-9-]*)")


def mentions(body: str) -> list[str]:
    """Logins @mentioned outside quotes and code, in order."""
    text = _INLINE_CODE.sub(" ", _QUOTE_LINE.sub(" ", _CODE_BLOCK.sub(" ", body)))
    return _MENTION.findall(_URL.sub(" ", text))


def normalise(body: str) -> str:
    text = _HTML_COMMENT.sub(" ", body)
    text = _CODE_BLOCK.sub(" ", text)
    text = _QUOTE_LINE.sub(" ", text)
    text = _INLINE_CODE.sub(" item ", text)
    text = _URL.sub(" link ", text)
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\uff0c", ",")
    text = text.replace("\uff1f", "?")
    text = _MENTION.sub("@user", text)
    lines = [" ".join(line.split()) for line in text.lower().splitlines()]
    return "\n".join(line for line in lines if line)


# ---------------------------------------------------------------- building blocks

I = r"(?:i|we|me and @user|@user and i)"  # noqa: E741  first person (incl. pairs/groups)
I_AM = r"(?:i'?m|im|i am|we'?re|we are|i'?ve been|i have been|we'?ve been|we have been)"
I_WILL = (
    r"(?:i going to|i'?ll|i will|i shall|we'?ll|we will|i'?m going to|i am going to|we'?re going to|"
    r"we are going to|i'?m gonna|im gonna|i gonna|me and @user will|@user and i will)"
)
IT = r"(?:this|it|that|the issue|this issue|this one|the bug|the task|item|these|them|those)"
WORK_VERB = (
    r"(?:work|take|pick|handle|tackle|grab|do|fix|solve|attempt|address|implement|cover|"
    r"start|claim|resolve|port|update|add|document|complete|finish|own|take care)"
)
SOFT_VERB = r"(?:try|look|help|contribute|give it|give this|investigate|explore|check|dig)"
PR = r"(?:pr|prs|pull request|pull-request|patch|fix|draft pr)"

Rule = tuple[str, str, re.Pattern[str]]


def _rules(category: str, strength: str, *patterns: str) -> list[Rule]:
    return [(category, strength, re.compile(p, re.MULTILINE)) for p in patterns]


# ---------------------------------------------------------------- un-claims (checked first)

RELEASE: list[Rule] = _rules(
    "unclaim",
    "",
    rf"\b{I_AM} (?:no longer|not) (?:going to )?(?:be )?(?:working|able to work|able to continue|"
    rf"able to finish|able to complete|pursuing)\b",
    rf"\b{I} (?:no longer|don'?t|do not|won'?t|will not) (?:really )?have (?:the |enough |much |"
    r"any )?(?:time|bandwidth)\b",
    r"\b(?:i )?(?:have|got) no (?:time|bandwidth) (?:to|for)\b",
    rf"\b{I} (?:can'?t|cannot|won'?t be able to|will not be able to|couldn'?t) (?:continue|finish|"
    r"complete|work on (?:this|it)|get to (?:this|it)|make it|pursue)\b",
    rf"\b{I_AM}? ?(?:stepping|step|stepped) (?:back|away|down)\b",
    r"\bunassign(?:ing)? (?:me|myself)\b",
    r"^\s*[/.#]unassign\b",
    r"\bfree to (?:take|pick|grab) (?:it |this )?(?:over|up)\b",
    r"\bsomeone else (?:can|could|may|should|is welcome to) (?:take|pick|work|grab|continue)\b",
    r"\b(?:happy|fine|ok|okay) for someone else to\b",
    r"\b(?:i'?ll|i will|i'?m going to) (?:leave|drop|abandon|release) (?:this|it)\b",
    r"\bgiving up on (?:this|it)\b",
    r"\b(?:un-?claim(?:ing)?|releasing (?:this|it|my claim))\b",
    r"\bhope (?:someone|somebody) (?:else )?(?:will )?(?:beat|pick|take)\b",
)

# ---------------------------------------------------------------- grants (maintainer -> someone)

GRANT_ANYONE: list[Rule] = _rules(
    "grant",
    "",
    r"\b(?:is|it'?s|its) all yours\b",
    r"\b(?:i'?ve|i have|just) assigned (?:it |this |the issue )?(?:to )?you\b",
    r"\bassigned (?:it |this |the issue )?to you\b",
)
GRANT_MAINTAINER: list[Rule] = _rules(
    "grant",
    "",
    r"^\s*/assign @user",
    r"\b(?:please )?go (?:right )?ahead\b",
    r"\bfeel free to (?:work|take (?:it|this|that|on|over|up)|pick|go|give it|tackle|start|"
    r"have a go|submit (?:a |the )?"
    r"(?:pr|fix|pull request)|open (?:a |the )?(?:pr|pull request))\b",
    r"\byou (?:can|could|may|are (?:very )?welcome to|'re (?:very )?welcome to) (?:take (?!a look)|"
    r"work|pick|"
    r"give it|tackle|go ahead|start|have a go|open a pr|submit a pr)\b",
    r"^(?:@user,? )?(?:sure|yes|yep|ok|okay|of course)[!,.]*\s*(?:@user)?[!,.]*\s*(?:please do|"
    r"go for it|you can|feel free|that'?d be great|that would be great|thanks)?[!. 😄🙂🎉👍]*$",
    r"^(?:@user,? )?please do\b(?!n)[!.]*",
    r"\bgo for it\b",
)

# ---------------------------------------------------------------- claims

CLAIM: list[Rule] = [
    # Bot / slash commands. pytorch: /assigntome; others: /assign /take /claim .take #take
    *_rules(
        "command",
        "strong",
        r"^\s*[/.#!]?(?:assigntome|assign-me|self-assign|take|claim|attempt|assign)\s*$",
        r"^\s*[/.#](?:assigntome|assign-me|self-assign|take|claim|attempt|assign)\b(?! @user)",
        r"^\s*take[.!]?\s*$",
    ),
    # Explicit asks: "can I work on this?", "assign me", "mind if I fix this one?"
    *_rules(
        "ask",
        "strong",
        rf"\b(?:can|could|may|shall|can't) (?:i|me and @user) (?:please |kindly |also |still |maybe )?"
        rf"(?:{WORK_VERB}|try|give it|give this|look into|contribute to|submit|open|raise|create|"
        r"send|get to|be assigned|get assigned|have (?:it|this|a go|a shot|a try)|go ahead|"
        r"jump on|join)\b",
        r"\b(?:please |kindly |pls |plz )?assign (?:this|it|the issue|that|this issue|this one|"
        r"this task)?\s*(?:issue |one |task )?(?:to )?me\b",
        r"\b(?:please |kindly |pls |plz )?assign me\b",
        rf"\b(?:mind|okay|ok|alright|fine|possible) if {I} (?:{WORK_VERB}|try|give|look|submit|"
        r"open|go ahead|jump)\b",
        rf"\b(?:would|will|is) it (?:be )?(?:alright|ok|okay|fine|possible|cool) (?:if|for) "
        rf"(?:{I}|me|us)\b",
        rf"\bam {I} allowed to\b",
        rf"\b{I}(?:'d| would) (?:like|love) to be assigned\b",
        r"\b(?:can|could) (?:you|someone) (?:please )?assign (?:this|it|the issue)? ?(?:to )?me\b",
        r"\b(?:can|could|may) (?:this|it|the issue|this issue)(?: issue)? be assigned to (?:me|us)\b",
    ),
    # Declarations: "I'll take this", "I'm working on it", "Working on `SimpleImputer`"
    *_rules(
        "declaration",
        "strong",
        rf"\b{I_AM} (?:currently |now |already |actively |also |still )?(?:working on|taking|"
        r"picking) (?:up|this|it|that|the|item|fix|implement|add|updat|document|port|"
        r"a (?:fix|pr|patch)\b|\S+$)",
        rf"\b{I_AM} (?:currently |now |already |also )?on (?:it|this|that)\b",
        rf"\b{I_AM} (?:currently |now |already |also )?looking into (?:this|it|that|the issue|"
        r"the fix|a fix)\b",
        r"\A(?:hi|hello|hey)?[\s,!]*(?:@user )?[ ,!]*(?:now |also |currently |still |i )?"
        r"(?:working|worked|work) (?:on|in)\b",
        rf"\b{I_WILL} (?:also |now |happily |gladly |definitely |be )?(?:{WORK_VERB}|working|"
        r"taking|picking|submit|open(?!-)|raise|send|create|make|look into|start working)\b",
        r"\bi can (?:also |definitely |happily )?(?:take|work|pick|handle|tackle|grab|do|fix|solve|"
        r"attempt|address|implement|cover|claim|own|take care)\b",
        rf"\A(?:thanks?[^.\n]*[.!,]\s*)?(?:will|gonna) (?:{WORK_VERB}|look into|submit|open|raise|"
        r"send|create)\b",
        r"\A\s*(?:taking|picking up|grabbing|tackling|claiming|claim)\b",
        rf"\b{I}(?:'d| would)? ?(?:like to|want to|wanna)? claim\b",
        r"\bcommenting to (?:mark|claim|reserve)\b",
        r"\A\s*(?:i'?m |im )?on it\b",
        r"\bdibs\b",
        r"\b(?:i|we) (?:working|work|doing|fixing|solving) (?:on )?(?:this|it|the issue|item)\b",
        rf"\b(?:{I_AM}|i was|we were) (?:currently |now |already |also )?(?:fixing|solving|implementing|addressing|"
        r"tackling|handling|porting|adding|updating|documenting|investigating|trying to (?:fix|"
        r"implement|solve|work|address))\b",
        r"\A(?:\W*@user\W*)?(?:hi|hello|hey)?[\s,!]*(?:looking into|trying to (?:implement|fix|solve|"
        r"work)|picking up|going to (?:work|take|fix|tackle|do)|gonna (?:work|take|fix|do))\b",
        rf"\b{I_WILL} (?:also |now )?be (?:working|taking|submitting|opening|raising|sending|creating|"
        r"making|looking|picking|fixing|tackling|handling|adding)\b",
        rf"\b{I_WILL} (?:also )?join\b",
    ),
    # Progress / PR announcements: "PR incoming", "I've opened #123", "fix ready"
    *_rules(
        "progress",
        "strong",
        rf"\b(?:i'?ve|i have|we'?ve|we have|i|we) (?:just |already )?(?:opened|created|raised|"
        rf"submitted|made|sent|pushed|filed|put up|drafted) (?:a |the |my |an initial )?(?:draft )?"
        rf"(?:{PR}|change)\b",
        rf"\A\s*(?:{PR}|change|fix submitted|fix|pull request) (?:is )?(?:incoming|coming|on (?:the|its|"
        r"it's) way|ready|submitted|in progress|is up|opened|here|raised|created|in #)",
        rf"\b{PR} (?:is )?(?:incoming|coming soon|on (?:the|its|it's) way|in progress)\b",
        r"\b(?:have|got) (?:a |the )?(?:fix|patch|pr|solution|working (?:fix|solution|version|"
        r"prototype|implementation)|draft)(?: for (?:this|it))?(?: ready| in progress| locally)\b",
        r"\b(?:i'?ve|i have) (?:a )?(?:fix|patch) (?:for (?:this|it)|ready)\b",
        rf"\b(?:will|going to|gonna|about to) (?:link|open|send|submit|raise|create|push) "
        rf"(?:a |the |my )?(?:draft )?{PR}\b",
        rf"\bshould be opening a {PR}\b",
        rf"\b{I_AM}? ?(?:have )?(?:started|begun|began) (?:working|looking|on|to work)\b",
        r"\bchange in progress\b",
        r"\b(?:i|we) (?:have )?(?:a )?(?:working )?(?:prototype|draft|implementation|fix) (?:ready|"
        r"locally|in progress|for this|working)\b",
        r"\b(?:have|got) a working (?:prototype|fix|solution|implementation|version|draft|patch)\b",
        rf"\b(?:worked out|put together|put up|prepared) (?:a |the )?(?:draft )?{PR}\b",
        rf"\b(?:raised|opened|submitted|created) (?:a |the )?(?:draft )?{PR}\b",
        r"\b(?:i'?ve|i have|we'?ve|we have) (?:locally |already |just )?(?:fixed|implemented|"
        r"done (?:the |some )?changes|made (?:the |some )?changes)\b",
        r"\A(?:\W*@user\W*)?(?:i )?(?:made|did|done) (?:some |the )?changes\b",
        rf"\b(?:have a look at|look at|review|check|see) my {PR}\b",
        rf"\b(?:filling in|writing up|preparing|polishing) (?:the |my |a )?{PR}\b",
    ),
    # Soft intent: "I'd like to give it a try", "let me try", "I'm interested in working on this"
    *_rules(
        "soft_intent",
        "weak",
        rf"\b{I}(?:'d| would| will|'ll)? (?:really |very |also |be |be very |be really |"
        r"definitely )?(?:like|love|happy|glad|keen|eager|willing|wish|want|wanna|hope|hoping|"
        r"plan|planning|interested|excited|intend|intending)(?: to| in)? (?:to )?(?:work|take|pick|try|tackle|"
        r"handle|give|contribute|help|fix|solve|attempt|do|claim|address|implement|add|look|start|"
        r"be assigned|submit|open|raise|work|working|taking|fixing|solving|contributing|helping|"
        r"pick|picking|tackling|get|jump|dig|investigate|lend)\b",
        rf"\b{I_AM} (?:really |very |also )?(?:interested|keen|eager|happy|glad|willing|excited)\b"
        r"[^.?!\n]{0,40}\b(?:work|take|fix|solve|contribut|help|tackl|pick|try|address)",
        rf"\b(?:let me|lemme|let us|let's) (?:{WORK_VERB}|{SOFT_VERB}|give)\b",
        rf"\b{I_WILL} (?:{SOFT_VERB}|have a (?:go|look|try|shot))\b",
        rf"\b{I} (?:can|could) (?:also )?(?:{SOFT_VERB}|have a (?:go|look|try))\b",
        r"\b(?:give|gave) (?:it|this) a (?:try|shot|go)\b",
        rf"\b{I} (?:would|'d) be (?:happy|glad|willing|keen|interested)\b",
        rf"\b(?:i|we) (?:want|wanna|wish) to (?:{WORK_VERB}|{SOFT_VERB}|be)\b",
        r"\A(?:\W*@user\W*)?(?:hi|hello|hey)?[\s,!]*(?:i'?m |i am |would be |i'?d be |we'?d be |"
        r"we are |also )?(?:happy|glad|keen|willing|eager) to (?:help|contribute|work|take|give|"
        r"try|fix|tackle|pick|look)\b",
        r"\b(?:would|'d) (?:love|like|be happy|be glad) to (?:be able to )?(?:work|take|try|tackle|"
        r"pick|help|contribute|fix|give|solve|handle|do|attempt|claim)\b",
        r"\b(?:would|will|'ll|'d) try (?:to|and) (?:work|fix|take|solve|tackle|implement|do|"
        r"address|make|help|contribute)\b",
        r"\b(?:giving|give|gave) (?:it|this|item|\S+) a (?:try|shot|go|stab)\b",
        r"\binterested in (?:working|fixing|taking|contributing|solving|tackling|picking|helping|"
        r"implementing|addressing)\b",
        rf"\b{I}(?:'m| am)? (?:plan|planning|decided|going) to (?:try|work|start|fix|take|make|"
        r"implement|add|tackle|contribute|look)\b",
        r"\bmy plan is to\b",
        rf"\b{I} (?:started|began) (?:taking a look|looking|to look|digging|investigating)\b",
        rf"\b{I}(?: and \S+)? (?:can|could) (?:open|submit|raise|send|make|create|contribute)\b",
        r"\b(?:more than |really |very |so )?(?:happy|glad|willing) to (?:help|contribute|work|take|"
        r"give|try|fix|tackle|pick|look into)\b",
        rf"\b{I} tried (?:tackling|fixing|to fix|solving|to solve|implementing|to implement)\b",
    ),
]

# ---------------------------------------------------------------- availability questions

QUESTION: list[Rule] = _rules(
    "availability_question",
    "",
    r"\bis (?:this|it|the issue|this issue|that)(?: issue)? (?:still )?(?:open|available|free|"
    r"being worked|taken|up for grabs|unassigned|assigned|resolved|fixed|solved|active|"
    r"open for contribution|claimed|done)\b",
    r"\b(?:is|are) (?:any|some)(?:one|body) (?:still |already |currently )?working on\b",
    r"\b(?:any|some)(?:one|body)(?:'s| is)? (?:still )?working on (?:this|it)\b",
    r"\bhas (?:any|some)(?:one|body) (?:already )?(?:picked|taken|started|claimed|fixed)\b",
    r"\bdo you (?:still )?need (?:a |any |some )?(?:help|contributor|someone|volunteer)",
    r"\bis (?:there )?(?:a|any) (?:pr|pull request|one) (?:open |already )?(?:for|on|working)\b",
    r"\bany (?:update|progress|news)s?\b.*\?",
    r"\bstill (?:open|available|valid|relevant|needed|unresolved)\s*\?",
)
