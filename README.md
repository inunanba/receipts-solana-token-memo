# Receipts — check the receipts before you buy a Solana token

**A verified memo sentence must point to the right stored CoinGecko or Solana fields. A sentence that cannot be verified is removed or held. In a held sentence, a clickable number can still have a receipt without verifying the sentence.**
On recorded data: author-written evidence-binding fixtures and separate memo-output tests exercise different guarantees. The evidence checker can confirm a number without confirming the sentence.

```bash
python3 -m receipts selftest                     # offline, no key, about a second
python3 -m receipts adversarial                  # same value in another field, wrong unit, stale, one-sided
open site/index.html                             # static replay page: no server, no key, no network
python3 -m receipts memo --replay fixtures/bonk  # a full memo from recorded responses
```

> Read-only research. Receipts never trades, signs a transaction or connects a wallet. Not financial advice.

**Demo video (2:41):** [watch / download the demo (MP4)](https://github.com/inunanba/receipts-solana-token-memo/releases/download/v1.0-demo/Receipts-Pitch-v7-Owner-Approved.mp4) · [release page](https://github.com/inunanba/receipts-solana-token-memo/releases/tag/v1.0-demo)

## Who it is for

Someone in a group chat gets a Solana token address and the message "this one is going to fly". Before they press buy, they paste the address into Receipts and get back a one-minute memo:

- what the market and DEX data say (price, market cap, liquidity, volume, holders, pool age)
- red flags checked against written rules (mint or freeze authority still live, Token-2022 permanent delegate or transfer fee, top holders owning most of the supply, thin liquidity, inflated volume, a brand-new pool, price gaps, honeypot flag)
- whether two independent sources agree (CoinGecko onchain data vs. reading the mint account straight from Solana)
- a receipt for every number, plus a list of what was removed and why

## How it works

```
collect  ->  facts  ->  draft  ->  verify  ->  memo
(evidence)   (named values  (sentences   (every number and   (kept sentences + receipts,
 stored with  read from a    with         yes/no re-read      removed sentences + reasons)
 URL, time,   path in one    citations)   from the stored
 sha256)      response)                   response)
```

1. **Collect.** Every response is stored as evidence with its URL, fetch time and sha256. API keys never go into evidence.
2. **Facts.** Each fact is a value read from a specific path in a specific response (for example `gt_info: data/attributes/holders/count`), or derived from other facts with a stated formula.
3. **Draft.** A template drafter writes sentences and cites the facts it used. No LLM is needed.
At memo output, only statements assembled by the internal drafter can be verified. Free text (including paraphrases) may retain clickable number receipts, but its full sentence stays held. No model endpoint is contacted.
4. **Verify.** Each number in a sentence is pinned to one field (`{cg.market_cap_usd}` in the template). The verifier re-reads that field from the stored response and checks, in order:
   - **pin**: the sentence says which field the number comes from. The verifier never guesses a source from the value.
   - **field**: the words in front of the number name that field ("market cap" is not "volume"), so the same value in another field does not pass.
   - **unit**: `$`, `%`, `x` or plain agree with the field.
   - **value**: the number equals the stored value at the precision shown ("$188.54M" must be within ±$5K).
   - **token**: the stored response says it is about this mint (a multi-chain coin is matched through its Solana address).
   - **time**: everything behind a sentence was fetched in one window, and none of it is older than the rest of the memo.
   Yes/no statements ("mint authority is revoked") must name the field, say what they assert, and match every source they cite.

   Outcomes: **verified**; **removed** with reason codes (`NO_SOURCE` · `FIELD_MISMATCH` · `UNIT_MISMATCH` · `VALUE_MISMATCH` · `POLARITY_MISMATCH` · `SUBJECT_MISMATCH` · `SOURCE_UNAVAILABLE` · `SOURCE_UNKNOWN` · `SOURCE_CONFLICT` · `STALE` · `TAMPERED` · `UNKNOWN_FACT` · `PIN_NOT_IN_TEXT`); or **held** (`UNPINNED_NUMBER`, `AMBIGUOUS_SOURCE`, `UNGROUNDED_QUALIFIER`: the sentence may be right, but it does not say where a number comes from, the value fits several fields, or it adds a comparison, time word or qualifier — 'doubled', 'yesterday's value', 'excluding reserves' — that the stored evidence does not support). A held sentence is never counted as verified. The number can still open its receipt.
5. **Memo.** Markdown, JSON, or the static replay page, with a header such as "16 verified · 0 removed · 0 held · 27 numbers pinned to a field and traced to data".

The field check reads the words before each number, so sentences are written with the field name first ("Market cap is $188.54M"). A reworded sentence that moves the name after the number is held or removed, not verified. This is a deliberate rule, not natural-language understanding.


## How CoinGecko API is used

| Data | Endpoint | Used for |
|---|---|---|
| Coin by contract | `/coins/solana/contract/{mint}` | price, market cap, 24h volume and change |
| Onchain token | `/onchain/networks/solana/tokens/{mint}` (GeckoTerminal) | DEX price, FDV, total liquidity, DEX volume, supply |
| Onchain token info | `/onchain/networks/solana/tokens/{mint}/info` | holder count, top-10 share, mint/freeze authority, honeypot flag |
| Onchain pools | `/onchain/networks/solana/tokens/{mint}/pools` | largest pool, its liquidity and age |
| Onchain top holders (needs a key) | `/onchain/networks/solana/tokens/{mint}/top_holders?holders=10` | the ten biggest holders; their sum is checked against the reported top-10 share, and the biggest one against Solana RPC |

Without a key, Receipts uses the public endpoints (`api.coingecko.com`, `api.geckoterminal.com`); the top-holders call returns 401 without a key and is skipped. With `COINGECKO_API_KEY` set, the same calls go to the Pro API, with the key sent in a header only and never stored in evidence, the replay page or the fixtures.
The CoinGecko price and the onchain DEX price are compared against each other (`x.price_gap_pct`).

## How Solana is used

- `getAccountInfo` (jsonParsed) on the mint gives the mint authority, freeze authority, supply, decimals and token program. For Token-2022 it also gives the extensions: permanent delegate, transfer fee, transfer hook, default-frozen accounts and pausable.
- `getTokenAccountsByOwner` (filtered to the mint) reads the biggest holder's balance straight from Solana, and the memo checks it against CoinGecko's listed share.
- `getTokenLargestAccounts` gives the 10 largest token accounts, as a second view of concentration. The public RPC node keeps answering HTTP 429 for this call, so the memo says it could not be checked; it works with your own endpoint.
- Mint and freeze authority are read from both Solana RPC and CoinGecko onchain data. When the two sources disagree, the memo raises a HIGH flag and drops the sentence written as agreement.
- RPC is public by default. Set `SOLANA_RPC_URL` to use your own endpoint. Any query string, such as a provider key, is stripped before the URL is stored.

## Run it

Requires Python 3.10+ and the standard library only.

```bash
cp .env.example .env          # optional; everything works keyless
python3 -m receipts memo <MINT>                 # live, public endpoints
python3 -m receipts memo <MINT> --json          # machine-readable
python3 -m receipts record <MINT> fixtures/x    # record a case for replay
python3 -m receipts selftest                    # groundedness self-test (offline)
python3 -m unittest discover -s tests -t .      # unit tests
```

## Static replay page (for judges)

`site/index.html` is one self-contained file: seven tabs (BONK, PayPal USD, USDC, a brand-new token, a Token-2022 transfer-fee mint, "Same-name check", and "Try to fool it"), one case per screen. Click any purple number to open its receipt (field, stored value, memo mint, endpoint, JSON path, fetch time, sha256). It contains recorded public responses only; it makes no network call and holds no key. Rebuild it with `python3 -m receipts site`.

[BONK, a well-known token: replay screenshot](docs/img/replay-bonk.png)
![CONTRA: Token-2022 transfer fee and its source receipt](docs/img/replay-contra.png)
![Same name, different mint: synthetic replay](docs/img/replay-namecheck.jpg)

### Same name, different address (v0.7)

Names and ticker symbols are not unique. The replay compares usable identity
records from its small saved dataset and shows full Solana mint addresses.
The same-name tab illustrates exact matches and formatting look-alikes with
three deliberately synthetic records; these are not actual tokens or scam findings.
For your own saved snapshots, run e.g. `python3 -m receipts namecheck fixtures/bonk fixtures/pyusd fixtures/usdc`.
It makes no calls and reports unavailable or conflicting records separately.
A usable identity requires the recorded response hash, requested mint and
Solana address field to agree; a shared ticker, name or normalized formatting
can warn about a different mint but cannot prove impersonation. No global
search, arbitrary typo/confusable detection, issuer endorsement or safety verdict.

![Try to fool it, including a correct number with added meaning](docs/img/replay-fool.png)
![A held sentence still opens the number's receipt](docs/img/replay-receipt.png)

## Adversarial cases

`adversarial/cases.json` fixes 37 look-alike sentences against evidence sets in `adversarial/stores/` (rebuild them with `python3 adversarial/build.py`). They cover the same value in another field, a pin that points at the wrong field, wrong units, a stale timestamp, a source present on one side only, a response about another token, a multi-chain coin, an edited response, opposite wording, and a correct number with added meaning (doubled, yesterday's value, excluding reserves, and the same idea generalized to other comparatives, time words and qualifiers). Correct controls without that added meaning stay verified, as does a 24h change sentence whose wording is backed by the change field. `tests/test_adversarial.py` also switches the field check off and confirms these cases then fail, so they do test the fix. These cases were written by the author; an independent set from another person is still welcome.

## Self-test (groundedness)

`fixtures/<case>/` holds recorded responses. `fixtures/bonk/_planted.json` mixes a naive memo with honest sentences:

- fabricated numbers, wrong units, invented statistics, opinions, wrong yes/no facts, a made-up name, a real number pinned to the wrong field, and a source that failed to load. All of these must be removed.
- honest sentences with pins, including coarser rounding and an LLM-style paraphrase. All of these must be kept.
- plausible sentences with no pin, and sentences whose numbers are right but which add a comparison, time or qualifier the source does not support. These must be held, never verified. The numbers can still show their receipts.
- a tamper check: changing one stored response breaks its hash, and every claim that relies on it is removed.

## What it never does

It never trades, signs, connects a wallet, stores keys or moves funds. It does not say "buy" or "sell". A clickable number in a held sentence is not an endorsement of the sentence.

## Screenshots

The screenshots above come from the replay page (BONK, PayPal USD, a Token-2022 transfer-fee mint, the look-alike cases, and a held sentence whose number still opens its receipt).

## Built during Long Tail

Everything in this repository was built from 1 Dec 2026 for the Long Tail hackathon (CoinGecko API × Superteam). It is not an existing project.

## Credits

Made by inunanba. Powered by [CoinGecko API](https://www.coingecko.com/en/api/). On-chain data provided by [GeckoTerminal](https://www.geckoterminal.com/) and Solana JSON-RPC. MIT License.

## Optional local workbench (v0.8)

The replay gets an eighth tab without changing the ordinary token memo. Choose
one recorded case, then:

1. Compare a full, case-sensitive Solana mint with a reference you supply. An
   exact address match is not issuer authentication or a safety decision.
2. See limited name-edit and address-edge similarity. The look-alike example
   is synthetic; a warning is not a scam verdict. No broad lookup is performed.
3. Apply your own pool-age and largest-holder thresholds to the selected
   capture. A pass means only that the recorded field meets that one rule.
   Missing, mismatched or conflicting data is held, never inferred.
4. Copy a Markdown card labelled unverified, with address, source, UTC timing
   and holds. If clipboard access is unavailable, the text stays selectable.
5. Optionally copy a JSON template and paste back a response. Use only
   pool_age_days, top_holder_pct or market_cap, with exact unit, value and
   listed source. The replay makes no model requests, never fetches pasted
   URLs, and never verifies a pasted sentence even when its number matches.
   Never include secrets. Invalid input, more than eight rows, and inputs over
   6,000 characters do not get interpreted as evidence.

Tests: `python3 -m unittest discover` and, for the local workbench logic,
`node --test tests/workbench.test.cjs`. The existing 37-case evidence-binding
fixture remains independent of these input-handling checks (both are local).
Replay rebuilding still uses `python3 -m receipts site`.

- [Mobile workbench screenshot](docs/img/replay-workbench-mobile.jpg)
- [Desktop workbench screenshot](docs/img/replay-workbench-desktop.jpg)
