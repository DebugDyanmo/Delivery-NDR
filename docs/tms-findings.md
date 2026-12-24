# TMS sandbox findings (probed 24 Dec 2026)

- Same Idempotency-Key + same body: replayed, no second write.
- New key + same body: a second write is created (double booking). Keys must stay fixed across retries.
- Same key + different body: the original result is returned silently.
- Errors: 422 with error.code: SUNDAY, BAD_DATE, BAD_SLOT, BAD_PINCODE; 404 NOT_FOUND; 401 without auth.
- Re-attempt window: today to +3 days (IST), never Sunday.
- Pincode check returns valid and serviceable separately.
- No rate-limit headers; the client counts requests itself.
