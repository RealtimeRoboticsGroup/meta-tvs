DESCRIPTION = "Tegra demo base image"

require demo-image-common.inc

IMAGE_FEATURES += " ssh-server-openssh"

ROOT_HOME = "/root"
FILESYSTEM_PERMS_TABLES = "files/fs-perms.txt"

# systemd starts the clock no earlier than /usr/lib/clock-epoch's mtime, which
# the reproducible rootfs otherwise sets to 2018.  Stamp it with when this
# image was built, so an Orin whose RTC has lost its time boots no earlier than
# that.  This has to follow reproducible_final_image_task, which image.bbclass
# appends before this.
stamp_clock_epoch() {
    touch -h --date=@$(date +%s) ${IMAGE_ROOTFS}${nonarch_libdir}/clock-epoch
}
IMAGE_PREPROCESS_COMMAND:append = " stamp_clock_epoch"
