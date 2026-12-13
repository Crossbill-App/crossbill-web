"""Device identifiers Crossbill reserves for itself."""

# What a Reading Session made in the browser records as its device, so browser
# reading is distinguishable from an e-reader's -- and so its content hash cannot
# collide with one from KOReader that began at the same instant.
#
# In ``domain/common`` because the modules that need the same string may not reach
# into each other: the web reader stamps it, and the resume path leaves the
# Reading Sessions wearing it out of the search for where *another* device left off.
WEB_READER_DEVICE_ID = "crossbill-web-reader"
