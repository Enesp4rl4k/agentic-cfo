"""Plain-Turkish words for the decision history's server-made files (export): the kind and the outcome of a decision,
and the kinds of later fact. The screen words the same things from `frontend/src/lib/i18n/messages`; the tests in
`tests/test_decision_history_labels.py` fail when a kind or a fact type has no word here, or when the kind words drift
from the screen's (one fact, one wording). An outcome, kind or fact with no word is written as a neutral phrase (`kind_label` & co.), never as its code.
"""
from __future__ import annotations

KIND_LABELS: dict[str, str] = {
    "category_correction": "Kategori düzeltmesi",
    "duplicate_resolution": "Olası mükerrer kaydı",
    "settlement_match": "Banka eşleşmesi",
    "held_run_release": "Bekleyen analiz kararı",
    "held_row_resolution": "Bekleyen satır yanıtı",
    "balance_reverification": "Satır bakiyelerinin yeniden kontrolü",
    "earlier_reading": "Önceki okumanın kaydı",
    "account_identity": "Hesap kimliği",
    "own_transfer": "Hesaplar arası aktarım",
    "base_currency_confirmation": "Şirket para birimi",
    "file_direction_answer": "Dosya yönü yanıtı",
    "direction_mapping": "Yön eşlemesi",
    "plan_change": "Ödeme planı değişikliği",
    "briefing_release": "Bülten gönderimi",
    "month_close": "Ay kapanışı",
    "smmm_onay": "Mali müşavir onayı",
    "erasure": "Silme",
    "automation_rule_change": "Otomatik kural (ilişkili taraf, tetikleyici, öğrenilmiş kural)",
    "counterparty_alias": "Karşı taraf adı eşlemesi",
    "customer_link": "Müşteri adlarının birleştirilmesi",
    "owner_statement": "Sahibin beyanı",
    "size_profile": "Şirket ölçeği",
    "authority_policy_change": "Yetki politikası",
    "member_change": "Üyelik değişikliği",
    "action_decision": "Öneri kararı",
    "packet_finalization": "Karar paketinin mühürlenmesi",
    "agent_conflict_resolution": "Ajan görüş ayrılığı kararı",
    "company_view_adoption": "Şirket görünümünün benimsenmesi",
    "security_setting_change": "Güvenlik ayarı (IP izin listesi)",
    "context_reset": "Şirket bağlamının sıfırlanması",
    "compliance_filing": "Uyum bildirimi (ihlal)",
    "column_mapping_acceptance": "Sütun eşlemesi onayı",
    "org_identity_change": "Şirket kimliği (VKN, ülke, paketler)",
    "materiality": "Önem eşiği",
    "briefing_recipients": "Mali müşavire bülten",
    "data_export": "Şirket verisi dışa aktarımı",
    "summary_prepared": "Haftalık özet hazırlandı",
    "retention_policy_change": "Saklama süreleri",
    "llm_data_mode_change": "Yapay zekâya giden veri",
}

OUTCOME_LABELS: dict[str, str] = {
    "linked": "Aynı müşteri olarak işaretlendi",
    "unlinked": "Birleştirme geri alındı",
    "confirmed": "Onaylandı",
    "rejected": "Reddedildi",
    "undone": "Geri alındı",
    "approved": "Onaylandı",
    "withdrawn": "Geri çekildi",
    "proposed": "Önerildi",
    "enabled": "Açıldı",
    "disabled": "Kapatıldı",
    "revoked": "Geri alındı",
    "created_disabled": "Kapalı oluşturuldu",
    "changed": "Değiştirildi",
    "reset": "Sıfırlandı",
    "accepted": "Kabul edildi",
    "certified": "İmzalandı",
    "breach_recorded": "İhlal kaydedildi",
    "marked_notified": "Kuruma bildirildi",
    "kept_separate": "Ayrı kayıt olarak tutuldu",
    "same_document": "Aynı belge",
    "corrected": "Düzeltildi",
    "sent": "Gönderildi",
    "requested": "İstendi",
    "prepared": "Hazırlandı",
    "scheduled": "Planlandı",
    "cancelled": "İptal edildi",
    "executed": "Yapıldı",
    "erasure_scheduled": "Silme planlandı",
    "erasure_cancelled": "Silme iptal edildi",
    "member_erased": "Üye verisi silindi",
    "approved_not_executed": "Onaylandı, yürütülmedi",
    "applied": "Uygulandı",
    "activated": "Etkinleştirildi",
    "smmm_added": "Mali müşavir eklendi",
    "smmm_removed": "Mali müşavir çıkarıldı",
    "removed": "Üyelikten çıkarıldı",
    "invited": "Davet edildi",
    "joined": "Katıldı",
    "invite_cancelled": "Davet iptal edildi",
    "answers_recorded": "Yanıtlar kaydedildi",
    "profile_confirmed": "Profil onaylandı",
    "created": "Oluşturuldu",
    "held": "Bekletildi",
    "overridden": "Geçersiz kılındı",
    "remembered": "Hatırlanacak",
    "updated": "Güncellendi",
    "proposal_acknowledged": "Öneri görüldü",
    "owner_override": "Sahip kararı",
    "finalized": "Mühürlendi",
    "closed": "Kapatıldı",
    "entered": "Kaydedildi",
    "chased": "Arandı",
    "chase_withdrawn": "Arama işareti geri alındı",
    "reminder_prepared": "Hatırlatma taslağı hazırlandı",
    "reported_done": "Yapıldı olarak bildirildi",
    "deferred": "Ertelendi",
    "dismissed": "Vazgeçildi",
    "same": "Aynı hesap",
    "different": "Farklı hesaplar",
    "only_income": "Hepsi gelir",
    "only_expense": "Hepsi gider",
    "mixed": "Karışık",
    "as_read": "Okunduğu gibi",
    "balance": "Bakiyeye göre",
    "inverted": "Ters çevrildi",
    "sign_correct": "İşaret doğru",
    "sign_inverted": "İşaret ters",
    "verified": "Doğrulandı",
    "unverified": "Doğrulanamadı",
    "weak": "Yalnızca varsayımla doğrulandı",
    "set_aside": "Toplamlardan çıkarıldı",
    "restored": "Yeniden toplamlara alındı",
    "accept_a": "A görüşü kabul edildi",
    "accept_b": "B görüşü kabul edildi",
    "custom": "Özel karar",
}

# Facts recorded after a decision (`services/decision_history`). None of them is a judgement.
FACT_LABELS: dict[str, str] = {
    "payment_matched": "Banka hareketi eşleşti",
    "plan_change_requested": "Ödeme tarihi değişikliği istendi",
    "plan_change_approved": "Ödeme tarihi değişikliği onaylandı",
    "plan_change_rejected": "Ödeme tarihi değişikliği reddedildi",
    "plan_change_withdrawn": "Ödeme tarihi değişikliği geri çekildi",
    "chase_marked": "Hatırlatma yapıldığı işaretlendi",
    "chase_withdrawn": "Hatırlatma işareti geri alındı",
    "entry_cancelled": "Çek/senet girişi iptal edildi",
}


UNKNOWN_KIND = "Diğer karar"
UNKNOWN_OUTCOME = "Kayda geçti"
UNKNOWN_FACT = "Kayıtlı bir gelişme"


def kind_label(kind: str) -> str:
    """The kind in words; a kind with no word is a neutral phrase, never the code."""
    return KIND_LABELS.get(kind, UNKNOWN_KIND)


def outcome_label(outcome: str) -> str:
    return OUTCOME_LABELS.get(outcome, UNKNOWN_OUTCOME)


def fact_label(fact_type: str) -> str:
    return FACT_LABELS.get(fact_type, UNKNOWN_FACT)
