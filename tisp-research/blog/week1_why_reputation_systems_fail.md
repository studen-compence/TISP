# Why Reputation Systems Fail

*Week 1 — TISP Research Project*

---

If you've spent any time in Web3, you've probably experienced the trust problem firsthand.

You meet someone with 1,000 five-star reviews on some DeFi marketplace. Their governance score is sky-high. They've participated in 47 DAOs. Then you transact with them — and they disappear.

How? The reviews were fake. The governance was farmed. The identity was a Sybil.

This is the reputation paradox: we desperately need trust signals in trustless systems, but every signal we create immediately becomes a target for manipulation.

I've been studying this for the last few months, and what I've found is that most reputation systems don't fail because of bad engineering — they fail because of a **fundamental mathematical impossibility** that their designers ignore.

---

## The Impossible Triangle

Here's the thing nobody wants to say out loud:

**Perfect decentralization, perfect anonymity, and perfect Sybil resistance are mathematically incompatible. You can have two of three. Never all three.**

- Perfect Decentralization + Perfect Sybil Resistance = No anonymity (expensive verification)
- Perfect Anonymity + Perfect Sybil Resistance = Centralized gatekeeper required
- Perfect Anonymity + Perfect Decentralization = No Sybil resistance (system gamed immediately)

Every major Web3 identity system has implicitly picked two and pretended the third was solved. It wasn't.

**Worldcoin** picked Sybil resistance and (partial) decentralization — sacrificed privacy with biometric scanning. Regulatory bodies are now questioning whether that was legal in dozens of countries.

**ENS + DID standards** picked decentralization and anonymity — no Sybil resistance at all. One whale can register 10,000 ENS names and pretend to be 10,000 different respected community members.

**Gitcoin Passport** tried to thread the needle with composable identity — but its Sybil resistance is probabilistic at best, and the system is essentially a credibility arms race.

None of them are wrong, exactly. They just haven't been honest about what they traded away.

---

## What Actually Happens in Practice

Let me show you what I mean with a concrete example.

I built a simple reputation network simulator — 100 honest users, 10 malicious ones using a basic **reciprocity inflation** attack (they just give each other perfect scores constantly).

Here's what the reputation multiplier looks like over 30 days:

```
Day  0: Malicious = 2.57x honest average
Day  5: Malicious = 4.16x honest average  
Day 10: Malicious = 4.21x honest average (peak)
Day 20: Malicious = 3.14x honest average (detection kicks in)
Day 30: Malicious = 2.78x honest average (equilibrium)
```

Without any detection, the 10 malicious agents have more than **4x** the reputation of the 100 legitimate ones by day 10. They'd easily win any governance vote, dominate any marketplace, and corrupt any trust-dependent decision.

This isn't hypothetical. This is what coordinated farming looks like at small scale.

---

## Why Single-Score Systems Are the First Mistake

The second fundamental error (after ignoring the impossible triangle) is collapsing identity into a single number.

"User X has a trust score of 87."

That number is a target. If you know exactly what you're optimizing for, you can optimize for it. One-dimensional systems are trivially gameable because attackers only need to farm one metric.

What's harder to game is a **multi-dimensional vector**:

- `governanceTrust`: 0.82
- `marketTrust`: 0.91
- `developerTrust`: 0.12
- `socialAuthenticity`: 0.34

Now you have to farm every dimension simultaneously. Governance reputation requires consistent voting patterns over time. Developer reputation requires verifiable code contributions. Social authenticity requires diverse interaction networks with realistic temporal entropy.

You can fake one. It's exponentially harder to fake four consistently.

In my simulations, switching from single-score to multi-dimensional scoring reduces the attacker advantage from 3.7x to 2.4x — without changing anything else. Just changing the scoring model.

---

## The Right Question

Most systems ask: "Is this user legitimate?"

That's a binary question with a binary answer, and it leads to binary systems (KYC or not, whitelisted or not) that fail at the edges.

The right question is: **"Is it economically rational for an attacker to farm this system?"**

If the cost of acquiring sufficient reputation through attack exceeds the value gained, rational attackers stop attacking. You don't need perfect detection. You need to make the attack uneconomical.

This is the framing I'm working from in the TISP project. Not "can we stop all Sybil attacks?" (we can't), but "can we make the expected value of a Sybil attack negative?"

---

## What TISP Is Studying

Over the next 9-12 months, I'm building a production-grade open-source simulator to answer these questions empirically:

1. How much reputation advantage can sophisticated attackers gain under different strategies?
2. What detection mechanisms have the best precision/recall trade-off?
3. Does multi-dimensional scoring actually improve resistance (and by how much)?
4. Is there an equilibrium where the arms race stabilizes?

The goal is a peer-reviewed paper with honest numbers — not marketing claims, not theoretical proofs without empirical validation, but simulation data that other researchers can replicate.

---

## Week 1 Results

This week I built the core simulator: `Agent`, `Interaction`, `ReputationGraph`, and the first two attack strategies.

The ugly truth from baseline experiments:

- **Simple Sybil** (10 accounts just giving each other 1.0) achieves a **1.66x** reputation advantage
- **Reciprocity Inflation** (coordinated mutual scoring) achieves **2.39x**
- **Behavioral Mimicry** (copying honest user patterns) achieves **1.57x** but is the *hardest to detect*

Detection results with the hybrid system (rules + heuristics + ML):
- Precision: 88% | Recall: 80% | F1: 84%

That false positive rate of ~2% is critical — 2% of innocent users incorrectly flagged is a real governance problem at scale.

---

## Next Week

Week 2: Implementing the full detection stack and starting the arms race analysis.

The question I'm most interested in: when attackers know exactly how the detection works, how much does their evasion rate improve? 

My hypothesis: whitebox knowledge helps, but behavioral signals (timing patterns, partner diversity, interaction entropy) are much harder to fake than people think.

---

*Following this project? Watch the GitHub repo for weekly updates. Code, data, and findings are all open-source. Issues and PRs welcome.*

*→ github.com/yourusername/tisp-research*
