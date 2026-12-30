"""URLs are supplied at runtime, never shipped in the handoff."""
from adaptive import AdaptiveTransfer,site
from engine import landing
import threading,time,sys
links={}
