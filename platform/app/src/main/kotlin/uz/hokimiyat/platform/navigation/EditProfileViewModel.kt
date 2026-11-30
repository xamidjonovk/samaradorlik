package uz.hokimiyat.platform.navigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.ProfileRepository
import uz.hokimiyat.core.network.api.DistrictDto
import uz.hokimiyat.core.network.api.UpdateProfileRequest

/**
 * Editable self-service profile. Accounts are admin-created; the user only
 * changes image, full name, birth date (age), gender and contacts here.
 */
data class EditProfileUiState(
    val loading: Boolean = true,
    val saving: Boolean = false,
    val uploadingAvatar: Boolean = false,
    val districts: List<DistrictDto> = emptyList(),
    val avatarUrl: String? = null,
    val fullName: String = "",
    val birthDate: String = "",
    val gender: String? = null,
    val phone: String = "",
    val email: String = "",
    val telegram: String = "",
    val districtId: String? = null,
    val addressLine: String = "",
    val message: String? = null,
)

@HiltViewModel
class EditProfileViewModel @Inject constructor(
    private val profileRepository: ProfileRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(EditProfileUiState())
    val state: StateFlow<EditProfileUiState> = _state.asStateFlow()

    init {
        load()
    }

    private fun load() {
        viewModelScope.launch {
            val districts = (profileRepository.districts() as? Result.Success)?.data ?: emptyList()
            when (val me = profileRepository.me()) {
                is Result.Success -> {
                    val u = me.data
                    _state.update {
                        it.copy(
                            loading = false,
                            districts = districts,
                            avatarUrl = u.avatarUrl,
                            fullName = u.fullName,
                            birthDate = u.birthDate.orEmpty(),
                            gender = u.gender,
                            phone = u.phone.orEmpty(),
                            email = u.email,
                            telegram = u.telegram.orEmpty(),
                            districtId = u.addressDistrictId,
                            addressLine = u.addressLine.orEmpty(),
                        )
                    }
                }
                is Result.Failure ->
                    _state.update { it.copy(loading = false, districts = districts, message = me.error.message) }
            }
        }
    }

    fun onFullName(v: String) = _state.update { it.copy(fullName = v) }
    fun onBirthDate(v: String) = _state.update { it.copy(birthDate = v) }
    fun onGender(v: String) = _state.update { it.copy(gender = v) }
    fun onPhone(v: String) = _state.update { it.copy(phone = v) }
    fun onEmail(v: String) = _state.update { it.copy(email = v) }
    fun onTelegram(v: String) = _state.update { it.copy(telegram = v) }
    fun onDistrict(id: String?) = _state.update { it.copy(districtId = id) }
    fun onAddressLine(v: String) = _state.update { it.copy(addressLine = v) }
    fun clearMessage() = _state.update { it.copy(message = null) }

    fun save(onSaved: () -> Unit) {
        val s = _state.value
        if (s.fullName.isBlank()) {
            _state.update { it.copy(message = "F.I.O. bo'sh bo'lishi mumkin emas") }
            return
        }
        _state.update { it.copy(saving = true) }
        viewModelScope.launch {
            val body = UpdateProfileRequest(
                fullName = s.fullName.trim(),
                phone = s.phone.trim().ifBlank { null },
                email = s.email.trim().ifBlank { null },
                birthDate = s.birthDate.trim().ifBlank { null },
                gender = s.gender,
                telegram = s.telegram.trim().ifBlank { null },
                addressDistrictId = s.districtId,
                addressLine = s.addressLine.trim().ifBlank { null },
            )
            when (val r = profileRepository.updateProfile(body)) {
                is Result.Success -> {
                    _state.update { it.copy(saving = false, message = "Saqlandi") }
                    onSaved()
                }
                is Result.Failure ->
                    _state.update { it.copy(saving = false, message = r.error.message ?: "Saqlab bo'lmadi") }
            }
        }
    }

    fun uploadAvatar(fileName: String, contentType: String?, bytes: ByteArray) {
        _state.update { it.copy(uploadingAvatar = true) }
        viewModelScope.launch {
            when (val r = profileRepository.uploadAvatar(fileName, contentType, bytes)) {
                is Result.Success ->
                    _state.update { it.copy(uploadingAvatar = false, avatarUrl = r.data.avatarUrl, message = "Rasm yangilandi") }
                is Result.Failure ->
                    _state.update { it.copy(uploadingAvatar = false, message = r.error.message ?: "Rasm yuklanmadi") }
            }
        }
    }
}
