package uz.hokimiyat.core.network.interceptor

import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.Interceptor
import okhttp3.Response

/**
 * Guards against server-issued `https -> http` redirect downgrades.
 *
 * Some endpoints (e.g. `/initiative` -> `/initiative/`) emit a 301 whose
 * `Location` header carries an `http://` scheme even though the request was
 * `https://`. OkHttp would follow it and the app would crash with
 * `UnknownServiceException: Cleartext communication ... not permitted`.
 *
 * This interceptor detects that case, rewrites the `Location` back to `https`
 * for the SAME host, and re-issues the request manually so OkHttp never sees
 * an http target. Cross-host redirects and genuine https targets pass through
 * untouched. Backend and nginx stay unchanged.
 */
object HttpsRedirectInterceptor : Interceptor {

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        val response = chain.proceed(request)

        if (!response.isRedirect) return response

        val location = response.header("Location") ?: return response
        val target = location.toHttpUrlOrNull()
            ?: request.url.resolve(location)
            ?: return response

        val downgrade = request.url.isHttps &&
            !target.isHttps &&
            target.host == request.url.host
        if (!downgrade) return response

        val secured = target.newBuilder().scheme("https").build()
        response.close()

        val followUp = request.newBuilder().url(secured).build()
        return chain.proceed(followUp)
    }
}
