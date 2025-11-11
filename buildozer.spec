[app]
title = Voice Cloner Companion
package.name = voicecloner
package.domain = org.aigemini
source.dir = .
source.include_exts = py,kv,json,txt
version = 0.1.0
orientation = portrait
fullscreen = 0
log_level = 2
requirements = python3,kivy,pydub
android.permissions = INTERNET,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE
android.packaging_options.abi_filters = armeabi-v7a,arm64-v8a,x86_64

[buildozer]
log_level = 2
warn_on_root = 0
