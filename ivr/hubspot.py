"""HubSpot client: create a Deal through the Cloudflare-fronted proxy.

Endpoint: POST {base_url}/crm/objects/2026-09/0-3  (0-3 = Deals)
Body:     {"properties": {"dealname": ..., "pipeline": ..., "dealstage": ..., ...}}
Response: the created object including its "id".
"""
import json
import time
import urllib.error
import urllib.request


class HubSpotError(Exception):
    pass


class HubSpotClient:
    def __init__(self, base_url, token, deal_path="/crm/objects/2026-09/0-3",
                 pipeline="default", dealstage=None, timeout=15, retries=2):
        self.url = base_url.rstrip("/") + deal_path
        self.token = token
        self.pipeline = pipeline
        self.dealstage = dealstage
        self.timeout = timeout
        self.retries = retries

    @classmethod
    def from_config(cls, cfg):
        h = cfg["hubspot"]
        return cls(h["base_url"], h["token"], h.get("deal_path", "/crm/objects/2026-09/0-3"),
                   h.get("pipeline", "default"), h.get("dealstage"))

    def build_properties(self, title, description="", amount=None, extra=None):
        props = {"dealname": title, "pipeline": self.pipeline}
        if self.dealstage:
            props["dealstage"] = self.dealstage
        if description:
            props["description"] = description
        if amount is not None:
            props["amount"] = str(amount)
        if extra:
            props.update(extra)
        return props

    def create_deal(self, title, description="", amount=None, extra=None):
        """Create a deal and return its id (str). Retries on 429/5xx/network errors."""
        if not title:
            raise HubSpotError("deal title is required")
        body = json.dumps({"properties": self.build_properties(title, description, amount, extra)},
                          ensure_ascii=False).encode("utf-8")
        last = None
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(self.url, data=body, method="POST", headers={
                "Authorization": "Bearer " + self.token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            })
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    deal_id = data.get("id")
                    if not deal_id:
                        raise HubSpotError("response has no id: %r" % (data,))
                    return str(deal_id)
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                last = HubSpotError("HTTP %s: %s" % (e.code, detail))
                if e.code != 429 and e.code < 500:
                    raise last  # client error: retrying will not help
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last = HubSpotError("network error: %s" % e)
            if attempt < self.retries:
                time.sleep(1.5 * (attempt + 1))
        raise last
