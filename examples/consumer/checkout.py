import parcel
from parcel import dispatch as send


def checkout(item):
    send(item, express=True)
    parcel.route("Recife", "Lisbon")
    return parcel.label(item)
