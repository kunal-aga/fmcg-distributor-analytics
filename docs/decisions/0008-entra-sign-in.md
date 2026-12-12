# 0008. Microsoft Entra sign-in, not Auth0

Build: 2 · Status: accepted

## Context
Claude's custom connectors sign in with OAuth and dynamic client registration: each new connection registers its own client. I started with Auth0, and its free plan's application limit filled up. Users include staff with Gmail addresses.

## Options considered
- Auth0: worked until the registrations piled up.
- API keys, or no auth: not acceptable for business data reachable from the internet.
- Microsoft Entra (free tier), with one pre-registered app per environment.

## Decision
Each environment has one Entra app registration. The server only validates tokens and holds no secret. Only users assigned to the app can sign in; Gmail users sign in with Google through Entra, and other guests with an email code. If the server is public and the sign-in settings are missing, it refuses to start.

## Consequences
Nothing piles up, and access is granted or removed in Entra with no deployment. The client ID is typed once when adding the connector. Group assignment needs a paid licence, so people are assigned one by one, and the access list has no history in Git. Tenant security defaults can block a guest signing in over a VPN.
