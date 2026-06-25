# Project-level R8 keep rules.

# ── Stack traces ─────────────────────────────────────────────────────────────
-keepattributes SourceFile,LineNumberTable
-renamesourcefileattribute SourceFile
-keepattributes *Annotation*, InnerClasses, Signature, Exceptions, EnclosingMethod, RuntimeVisibleAnnotations, RuntimeVisibleParameterAnnotations, RuntimeVisibleTypeAnnotations, AnnotationDefault

# ── kotlinx.serialization ────────────────────────────────────────────────────
# Verbatim from https://github.com/Kotlin/kotlinx.serialization#android — the
# {*;} pattern on @Serializable classes is NOT enough: it misses sealed
# hierarchies + data objects + the synthetic $$serializer nested class. The
# rule below preserves the generated serializer + Companion.serializer() that
# Compose Navigation 2.8 typed routes (sealed Route) reach via reflection.
-dontnote kotlinx.serialization.AnnotationsKt
-keepclassmembers class kotlinx.serialization.json.** {
    *** Companion;
}
-keepclasseswithmembers class kotlinx.serialization.json.** {
    kotlinx.serialization.KSerializer serializer(...);
}

-keep,includedescriptorclasses class uz.hokimiyat.**$$serializer { *; }
-keepclassmembers class uz.hokimiyat.** {
    *** Companion;
}
-keepclasseswithmembers class uz.hokimiyat.** {
    kotlinx.serialization.KSerializer serializer(...);
}

# data object INSTANCE fields — Compose Navigation reflects on them.
-keepclassmembers @kotlinx.serialization.Serializable class uz.hokimiyat.** {
    public static ** INSTANCE;
}

# Sealed Route hierarchy — keep the parent + nested object/class entries so
# androidx.navigation NavType resolution doesn't NPE on a stripped subtype.
-keep class uz.hokimiyat.platform.navigation.Route { *; }
-keep class uz.hokimiyat.platform.navigation.Route$* { *; }

# ── Compose Navigation typed routes ──────────────────────────────────────────
-keep class * extends androidx.navigation.NavType { *; }
-keep,allowobfuscation,allowshrinking class androidx.navigation.serialization.** { *; }

# ── Retrofit ─────────────────────────────────────────────────────────────────
-keep,allowobfuscation,allowshrinking interface retrofit2.Call
-keep,allowobfuscation,allowshrinking class retrofit2.Response
-keep,allowobfuscation,allowshrinking class kotlin.coroutines.Continuation
-keep interface uz.hokimiyat.core.network.api.** { *; }
-keep interface uz.hokimiyat.core.network.auth.** { *; }
-dontwarn okhttp3.internal.platform.**
-dontwarn org.conscrypt.**
-dontwarn org.bouncycastle.**
-dontwarn org.openjsse.**

# ── Room ─────────────────────────────────────────────────────────────────────
-keep class uz.hokimiyat.core.database.entity.** { *; }
-keep class uz.hokimiyat.core.database.HokimiyatDatabase { *; }
-keep class uz.hokimiyat.core.database.HokimiyatDatabase_Impl { *; }
-keep @androidx.room.Entity class * { *; }
-keep @androidx.room.Dao class * { *; }
-keep class * extends androidx.room.RoomDatabase { *; }
-keepclassmembers class * {
    @androidx.room.* <methods>;
}

# ── Hilt / Dagger ────────────────────────────────────────────────────────────
# Most Hilt/Dagger keep rules ship as consumer-rules from the AARs. These
# defensive rules cover annotation-driven reflection edge cases only.
-keepclassmembers,allowobfuscation class * {
    @dagger.* <methods>;
    @dagger.* <fields>;
    @javax.inject.* <methods>;
    @javax.inject.* <fields>;
}

# ── Sentry ───────────────────────────────────────────────────────────────────
-keep class io.sentry.** { *; }
-dontwarn io.sentry.**
