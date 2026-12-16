# Verified native browsing

The browsers show a consumer what is on an account-verified phone and act on it.
They hold no model policy, learning, persona configuration or history.
The consumer owns the dataset it builds, its retention, relevance decisions and schedules.

Consumers do not duplicate selectors, screen parsing or gestures: a new platform or device capability extends Taktik.

- Pass deadlines and cancellation to the one `Phone` of the session, and close it before releasing its device lock.
- Check the result of every mutation.
  An uncertain one may have happened, so it is not retried blindly.
- The browser of the platform verifies the account and the state of the post.
  `Phone` does not.
- Two posts with the same content key cannot be told apart.

Each platform's guide states what was validated and its known limits: [Facebook](facebook-operations.md), [Reddit](reddit-operations.md) and [X](x-operations.md).
