"""Parcel 2.x release candidate, for the offline demo."""


def dispatch(item, *, priority="normal"):
    return item, priority


def route(destination, origin, /):
    return origin, destination


def label(item, *, locale="en"):
    return str(item)
