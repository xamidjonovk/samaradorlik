# Project-level R8 keep rules.
# Detailed serialization / Hilt / Retrofit rules land in projects-yjc.15.

# kotlinx.serialization — keep @Serializable companions
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.AnnotationsKt

# Retrofit
-keep,allowobfuscation,allowshrinking interface retrofit2.Call
-keep,allowobfuscation,allowshrinking class retrofit2.Response
