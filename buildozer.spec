[app]
title = Voiceover Studio
package.name = voiceoverstudio
package.domain = org.elias
source.dir = .
source.include_exts = py
version = 1.0
requirements = python3,kivy==2.3.0,pyjnius,android
orientation = portrait
fullscreen = 0
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = armeabi-v7a
android.permissions = WRITE_EXTERNAL_STORAGE
android.extra_manifest_xml = ./queries.xml
android.accept_sdk_license = True
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
