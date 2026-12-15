"""Every English label the Reddit readers match, so that another language is an addition."""

import re

HOME = "Home"
YOU = "You"
FOR_YOU = "For You"
SEARCH = "Search Reddit"
BACK = "Back"
SEND = "Send"
POSTS_TAB = "Posts"
POST_MENU = "Post menu"
RATING_QUESTION = "Are you enjoying Reddit?"
RATING_CHOICES = ("Not really", "Love it!")
COPY_LINK = "Copy link"
SAVE = "Save"
UNSAVE = "Unsave"
SHOW_FEWER = "Show fewer posts like this"
# The Leave control of a community asks first, in a dialog whose confirming button reads Leave.
LEAVE = "Leave"
CANCEL = "Cancel"
# The comment field at the bottom of a post detail, drawn over the end of its column.
JOIN_CONVERSATION = "Join the conversation"
NEXT_COMMENT = "Next comment"
ACCOUNT_PREFIX = "u/"
COMMUNITY_PREFIX = "r/"
# Reddit draws an invisible byte order mark after `r/` in the community header and toolbar.
INVISIBLE = "\ufeff"

# A community's membership control, in its header and in its toolbar, and the dialog Leave asks in.
MEMBERSHIP = re.compile(
    rf"(?P<action>Join|Leave) r/{INVISIBLE}?(?P<community>[A-Za-z0-9_]+)"
)
LEAVE_QUESTION = re.compile(rf"Leave r/{INVISIBLE}?(?P<community>[A-Za-z0-9_]+)\?")
# The receipt a hidden post leaves in its place names its community in the choice not to
# recommend it, and offers to undo the hiding.
HIDDEN_COMMUNITY = re.compile(r"Don't recommend r/(?P<community>[A-Za-z0-9_]+)")
UNDO_HIDE = "Undo hide and all feed adjustments"

# A post's visible text is merged into one content description, in this order. `From` names the
# community on Home and the author in a community's own feed, where a moderator is marked. The
# title and the body are separated by a plain ", " that the title or the body may also hold, so
# they are split by the post reader, not here.
POST_DESCRIPTION = re.compile(
    r"From (?P<origin>[^,]+)(?:, a mod)?, Posted (?P<age>[^,]+), "
    r"(?P<translated>Translations available, )?"
    r"(?P<text>.*?)"
    r"(?:, (?P<media>Video|Image gallery))?"
    r", (?P<score_label>(?P<score>\d+) upvotes?), (?P<comments>\d+) comments?"
    r"(?:, Reposted (?P<reposts>\d+) times?)?",
    re.DOTALL,
)
DESCRIBED_MEDIA = {"Video": "video", "Image gallery": "album"}
# Between the title and the body when the post has a flair, which then splits them for certain.
FLAIR = ", Flair: "

# A search result card: its title, its community and its age, then its counts, which a card cut
# by the bottom of the screen may lack in part.
SEARCH_RESULT = re.compile(
    r"(?P<title>.*), Posted in r/(?P<community>\S+) (?P<age>[^,]+)(?P<counts>, .*)?",
    re.DOTALL,
)
SEARCH_COUNTS = re.compile(
    r", (?P<score_label>(?P<score>[\d,]+) upvotes?) • (?P<comments>[\d,]+) comments?"
)

# The post detail: its header, the counts row that ends the post, and the rows of its thread.
DETAIL_HEADER = re.compile(
    r"Posted by u/(?P<author>[^,]+), Posted in r/(?P<community>[^,]+), (?P<age>[^,]+)"
    r"(?:, .*)?",
    re.DOTALL,
)
DETAIL_COUNTS = re.compile(r"[\d,]+ votes?, [\d,]+ comments?(?:, .*)?")
# The author, then marks such as Moderator, badges and a flair in brackets, then the age and the
# score; a collapsed comment names only its author and age.
COMMENT_HEADER = re.compile(
    r"Level (?P<depth>\d+) comment by (?P<author>[^,]+)(?P<rest>(?:, .*)?)", re.DOTALL
)
COMMENT_AGE = re.compile(
    r", (?P<age>\d+ (?:second|minute|hour|day|week|month|year)s? ago|just now)"
    r"(?:, (?P<score_label>(?P<score>-?[\d,]+) votes?))?(?:, [^,]*awards?)?$"
)
MORE_REPLIES = re.compile(r"(?P<count>\d+) more repl(?:y|ies)")

# The full-screen media viewer: what its content shows, and the post it names.
VIEWER_MEDIA = re.compile(r"(?P<kind>Image|Video), overlays (?:visible|hidden)")
VIEWER_TITLE = "Post title, "
VIEWER_BODY = "Post body, "
