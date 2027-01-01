# vp8enc, which AOS's camera_streamer uses for a browser that can't decode H.264.
# Firefox can't until it has downloaded a plugin from the internet.
PACKAGECONFIG:append = " vpx"
