package uz.hokimiyat.core.i18n

/**
 * Languages shipped under [resourceConfigurations] in core:i18n's Gradle file.
 * Keep in sync with res/values{,-en}/strings.xml — the LocaleManager refuses
 * any tag not listed here so we never set the system to a language we have no
 * translations for.
 */
object SupportedLocales {

    const val DEFAULT_TAG: String = "uz"

    val tags: List<String> = listOf("uz", "en")

    fun isSupported(tag: String): Boolean =
        tags.any { it.equals(tag, ignoreCase = true) }
}
