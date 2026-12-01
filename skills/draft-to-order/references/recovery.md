# Recovery after a conversion

Converting the same draft again never makes a second order from it: Vektor answers with the order the first conversion made, or finishes that conversion. So the safe repair for an unknown outcome is to read the draft and, when it is still pending, convert that same draft once more with the same key. An order search by reference is no evidence either way: an order with the same reference may be another load. Never convert a different draft, never make a new draft, and never patch a draft to get past an unknown outcome. Patch only with a value the user gives for a field a refusal names.

Recovery converts this draft at most once more after the conversion that did not answer with an order, whatever the answers. Once any conversion of this draft in this conversation ended with an unknown outcome, treat every later answer that is not an order as unknown too, never as a failure.

| The conversion answers | What to do |
| --- | --- |
| An order id or order number | Read the order back and report it. |
| No answer, a timeout, `Unavailable`, `Internal`, or any answer not listed below | The order may exist. Read the draft with `drafts_Draft_Retrieve` up to three times over about a minute. A NotFound with reason `DRAFT_CONVERTED_TO_ORDER` names the order: read it back and report it. If the draft is still pending after those reads, convert the same draft once more. If that does not answer with an order either, stop and tell the user the order may exist and to check the orders or the draft in Vektor before trying again. |
| FailedPrecondition with reason `DRAFT_SUBMISSION_LOCKED` | An earlier submission of this draft is unresolved. Convert the same draft once more at most; if that does not answer with an order, stop and tell the user a person must resolve the draft in Vektor. |
| FailedPrecondition saying durable order recovery is unavailable | Stop and tell the user a person must resolve the draft in Vektor. Do not retry or patch. |
| FailedPrecondition with reason `DRAFT_SUBMISSION_CHANGED` | The draft changed while it was being submitted. Read it again, validate it, show the summary again and ask for approval again, once. That approval starts a new conversion. |
| FailedPrecondition with reason `SPLIT_PLAN_NEEDS_SPLIT_CREATE` | A person submits a draft with a split plan from the order composer in Vektor. Stop and say so. |
| PermissionDenied or Unauthenticated, with no earlier unknown outcome | Do not retry. Say Vektor refused the conversion: the user's permissions do not allow it, or they need to sign in again. Stop. |
| InvalidArgument, or another FailedPrecondition, with no earlier unknown outcome | Report the field or condition it names. Fix it only from the user's answer, validate again, and ask for approval again before a new conversion. If the patch is refused because the submission is locked, stop and tell the user a person must resolve the draft in Vektor. |
| NotFound | Read the draft. A reason of `DRAFT_CONVERTED_TO_ORDER` names the order: read it back and report it. If the draft is not found, it was deleted or belongs to another user or company: stop, and check the company and who made the draft. If the draft is still pending, the NotFound named something the order refers to, such as an equipment type or the company: report it and handle it as the row above. |
| AlreadyExists | Do not convert again. Tell the user Vektor refused the conversion because a different request is already recorded for this draft, and that a person should check the draft in Vektor. |

A reference check that finds an order with the same reference shows that such an order exists, not that this conversion created it. Report an order as created only from a conversion that answered with it or from a draft read that names it.
