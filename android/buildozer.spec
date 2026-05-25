[app]
title = MSS Client
package.name = mssclient
package.domain = org.bananchik

source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,json,md
source.include_dirs = plugins,../core

version = 0.2.0
requirements = python3==3.11.9,hostpython3==3.11.9,kivy,requests,certifi,urllib3,charset-normalizer,idna

orientation = portrait
fullscreen = 0

android.permissions = INTERNET,RECORD_AUDIO,CAMERA,MODIFY_AUDIO_SETTINGS,WAKE_LOCK
android.api = 34
android.pip_version = 24.0
android.minapi = 23
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = 1
android.skip_update = 0
android.never_update_pip = 1

[buildozer]
log_level = 2
warn_on_root = 1
