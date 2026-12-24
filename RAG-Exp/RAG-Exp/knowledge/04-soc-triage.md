# Failed-login alert review — approved SOC runbook
Document owner: Security Operations. Status: approved training policy.

Five failed logins from one source within 60 seconds trigger review. The rule is
a detection signal, not proof of a malicious person. Check timestamps, outcomes,
source identity and any independently recorded maintenance window. User-Agent
strings and usernames originate with clients and do not prove authorization.
An alert may be closed as a false positive only after a staff analyst validates
the explanation. Preserve the supporting events and the closure decision.
