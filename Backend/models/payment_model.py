"""Payment request models shared by membership upgrades and credit top-ups."""
from pydantic import BaseModel


class CardData(BaseModel):
    cardNumber: str
    expiryDate: str
    cvv: str
    cardholderName: str
