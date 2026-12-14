"""Compact paired complete-field estimates with a fixed reporting stream."""
import math
from functools import lru_cache

@lru_cache(maxsize=4096)
def binomial_interval(wins,n,alpha=.05):
    """Exact two-sided Clopper–Pearson inversion for fixed Bernoulli fields."""
    if not n:return None
    def cdf(k,p):
        if p<=0:return 1.
        if p>=1:return float(k>=n)
        # Sum the decreasing tail from its largest mass. Avoid repeating
        # lgamma for every term of each of the 48 bisection steps.
        complement = k < n and k >= n*p
        if complement:
            k,p = n-k-1,1-p
        if p==0:return 0. if complement else 1.
        log_mass = (math.lgamma(n+1)-math.lgamma(k+1)-math.lgamma(n-k+1)
                    +k*math.log(p)+(n-k)*math.log1p(-p))
        term = total = math.exp(log_mass)
        odds = (1-p)/p
        while k:
            term *= (k/(n-k+1))*odds
            before = total
            total += term
            if total == before:break
            k -= 1
        return max(0.,1-total) if complement else min(1.,total)
    def invert(k,target):
        lo,hi=0.,1.
        for _ in range(48):
            mid=(lo+hi)/2
            if cdf(k,mid)>target:lo=mid
            else:hi=mid
        return (lo+hi)/2
    return [invert(wins-1,1-alpha/2) if wins else 0.,invert(wins,alpha/2) if wins<n else 1.]

def paired_binomial_interval(pairs,alpha=.05):
    """Fixed-plan bound for P(B wins, A loses) - P(A wins, B loses).

    Each discordance count is marginally binomial. Two exact intervals, each
    with error alpha/2, jointly cover with error at most alpha by union bound;
    independence between the two counts is neither assumed nor required.
    """
    if not pairs:return None
    plus=sum(not a and b for a,b in pairs);minus=sum(a and not b for a,b in pairs)
    positive=binomial_interval(plus,len(pairs),alpha/2)
    negative=binomial_interval(minus,len(pairs),alpha/2)
    return [max(-1.,positive[0]-negative[1]),min(1.,positive[1]-negative[0])]


@lru_cache(maxsize=4096)
def schedule_interval(wins,n,alpha):
    """Two-sided Chernoff inversion for independent, unequal probabilities.

    Conditional on the full field schedule the seeds are independent. By
    concavity of log, the binomial MGF at the mean probability dominates
    the product of the per-race Bernoulli MGFs. No iid assumption on teams.
    """
    if not n:return None
    x = wins/n
    cutoff = math.log(2/alpha)/n
    def endpoint(outside):
        inside = x
        for _ in range(50):
            p = (inside+outside)/2
            if p==inside or p==outside:break
            divergence = ((x*math.log(x/p) if x else 0.) +
                          ((1-x)*math.log((1-x)/(1-p)) if x<1 else 0.))
            if divergence>cutoff:
                outside = p
            else:
                inside = p
        return outside
    return [endpoint(0.) if wins else 0.,endpoint(1.) if wins<n else 1.]



@lru_cache(maxsize=4096)
def paired_win_interval(gains, losses, n, alpha=.05):
    """Invert a two-sided mixture of fixed bets on matched win differences.

    For X_i in {-1,0,1}, let d be the average of the individual means.
    For a fixed bet 0<b<1, independence conditional on the schedule gives

        E[prod(1+b X_i)] = prod(1+b E[X_i]) <= (1+b d)**n.

    Thus the ratio is a nonnegative test with expectation <= 1. Mix bets
    set by n alone, allocate half of alpha to each sign and invert Markov's
    inequality. No common win probability is required, nor a normal
    approximation. This is for fixed sample sizes, not optional stopping.
    """
    if n == 0:
        return None
    if not (0 <= gains and 0 <= losses and gains+losses <= n and 0 < alpha < 1):
        raise ValueError('Invalid paired counts or significance level.')
    # Spread stakes across a common rate of split outcomes and a few
    # rarer regimes. A single near-unit stake protects all-tie fields.
    cutoff = math.log(2/alpha)
    bets = [(min(.96, math.sqrt(2*cutoff/(n*q))),weight)
            for q,weight in ((.55,.24),(.23,.35),(.07,.16),(.014,.10))]
    bets.append((.999,.15))
    def lower(plus,minus):
        terms = [(b,math.log(w)+plus*math.log1p(b)+minus*math.log1p(-b)-cutoff)
                 for b,w in bets]
        outside,inside = -1.,(plus-minus)/n
        for _ in range(45):
            d = (outside+inside)/2
            total = 0.
            for b,base in terms:
                log_value = base-n*math.log1p(b*d)
                if log_value >= 0.:
                    total = 1.
                    break
                total += math.exp(log_value)
            if total >= 1.:
                outside = d
            else:
                inside = d
        return max(-1.,outside-1e-12)
    return (lower(gains,losses),-lower(losses,gains))



def paired_schedule_interval(pairs,alpha=.05):
    """Fixed-size, matched interval conditional on the sampled schedule."""
    if not pairs:
        return None
    gains = sum(not a and b for a,b in pairs)
    losses = sum(a and not b for a,b in pairs)
    return list(paired_win_interval(gains,losses,len(pairs),alpha))
