# Exposed API key response — approved company policy
Document owner: Security Engineering. Status: approved training policy.
Company: Northstar Learning, a fictional training organization.

Question covered: What should staff do when an API key is exposed in a public repository?

If an API key is exposed, revoke the exposed key immediately through the owning
service. Create a replacement with the smallest required permissions and update
the consuming application. Deleting a repository commit alone does not revoke a
credential. Review access logs for use of the exposed key, preserve incident
evidence, and notify the security team through the internal incident queue.
Do not mark an exposure resolved merely because a build is still working.
Customer support must never request that a real secret be pasted into chat.
