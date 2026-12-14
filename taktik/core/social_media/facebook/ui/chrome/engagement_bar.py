"""The engagement bar under a post, and where its comment count is.

One account shows the count inside the Comment button ("Comment, 211 comments"), and that button
opens the comments. Another shows a counts row ("7.5K reactions, 923 comments, 154 shares") above a
plain "Comment" button, and that button opens the composer with the keyboard instead; the row's
"923 comments" opens the comments. The comment count is the entry to the comments in both.
"""

import re

SHARE = "Share button. Double tap to share the post."
COMMENT_COUNT = re.compile(r"(?:Comment, )?[\d.,KMB]+ comments?")


def is_comment_button(label):
    return label == "Comment" or label.startswith("Comment, ")


def is_comment_count(label):
    return COMMENT_COUNT.fullmatch(label) is not None


def has_engagement_bar(labels):
    return SHARE in labels and any(map(is_comment_button, labels))
