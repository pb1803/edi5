from scripts.mine_ci_expansion import rate_limit_delay
def test_rate_limit_delay_respects_server_reset():
    assert rate_limit_delay({'X-RateLimit-Reset':'160'},True,now=100)==65
    assert rate_limit_delay({'Retry-After':'120'},False,now=100)==125
    assert rate_limit_delay({},False,now=100)>=60
