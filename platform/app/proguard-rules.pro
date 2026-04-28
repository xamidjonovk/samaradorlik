# Project-level R8 keep rules.
# Detailed serialization / Hilt / Retrofit rules land in projects-yjc.15.

# Preserve line numbers for Sentry stack traces (mapping.txt resolves the rest).
-keepattributes SourceFile,LineNumberTable
-renamesourcefileattribute SourceFile

# kotlinx.serialization — keep @Serializable companions
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.AnnotationsKt

# Retrofit
-keep,allowobfuscation,allowshrinking interface retrofit2.Call
-keep,allowobfuscation,allowshrinking class retrofit2.Response

# Sentry — plugin ships consumer rules; this is a defensive belt-and-braces
# in case the auto-installed AAR misses on a future plugin bump.
-keep class io.sentry.** { *; }
-dontwarn io.sentry.**
