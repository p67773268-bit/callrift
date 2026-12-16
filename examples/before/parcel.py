"""Parcel 1.x public API, for the offline demo."""


def dispatch(item, *, express=False):
    return item, express


def route(origin, destination, /):
    return origin, destination


def track(code):
    return code


def label(item):
    return str(item)
