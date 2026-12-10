from typing import Literal

from pydantic import BaseModel


class PaymentOut(BaseModel):
    payment_id: str
    checkout_url: str
    amount: int


class PaymentWebhook(BaseModel):
    payment_id: str
    status: Literal["succeeded", "failed"]
