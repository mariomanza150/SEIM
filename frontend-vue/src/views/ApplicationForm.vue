<template>
  <div class="application-form-page" data-tour="application-form-page">
    <div data-tour="application-form-header">
    <PageHeader
      :title="isEditMode ? t('applicationFormPage.titleEdit') : t('applicationFormPage.titleNew')"
      :subtitle="isEditMode ? t('applicationFormPage.subtitleEdit') : t('applicationFormPage.subtitleNew')"
      icon-class="bi bi-file-earmark-plus"
    >
      <template #breadcrumb>
        <PageBreadcrumb
          :aria-label="t('applicationFormPage.breadcrumbAria')"
          :items="[
            { to: { name: 'Dashboard' }, label: t('route.names.Dashboard') },
            { to: { name: 'Applications' }, label: t('route.names.Applications') },
            { label: isEditMode ? t('applicationFormPage.breadcrumbEdit') : t('applicationFormPage.breadcrumbNew') },
          ]"
        />
      </template>
    </PageHeader>
    </div>

    <PageStateShell
      :loading="loading"
      skeleton="cards"
      :loading-label="loadingMessage"
    >
      <div class="row">
        <div class="col-lg-8">
          <div class="card">
            <div class="card-body">
              <form data-testid="application-form" @submit.prevent="handleSubmit">
                <div
                  v-if="eligibilityRequired"
                  class="card border border-warning mb-4"
                  data-testid="application-eligibility-section"
                >
                  <div class="card-header bg-warning-subtle">
                    <h5 class="mb-0">
                      <i class="bi bi-mortarboard me-2"></i>{{ t('applicationFormPage.profileEligibilityTitle') }}
                    </h5>
                  </div>
                  <div class="card-body">
                    <p class="text-muted small">{{ t('applicationFormPage.profileEligibilityIntro') }}</p>
                    <div class="row g-3">
                      <div class="col-md-6">
                        <label for="application-profile-ingress" class="form-label">
                          {{ t('profilePage.ingressDate') }}
                          <span v-if="!hasProfileSemesterOverride">*</span>
                        </label>
                        <input
                          id="application-profile-ingress"
                          v-model="profileEligibility.ingress_date"
                          type="date"
                          class="form-control"
                          :required="!hasProfileSemesterOverride"
                          data-testid="application-profile-ingress"
                        >
                      </div>
                      <div class="col-md-6">
                        <label for="application-profile-semester" class="form-label">
                          {{ t('profilePage.currentSemester') }}
                          <span v-if="!profileEligibility.ingress_date">*</span>
                        </label>
                        <input
                          id="application-profile-semester"
                          v-model.number="profileEligibility.current_semester"
                          type="number"
                          min="1"
                          step="1"
                          class="form-control"
                          :required="!profileEligibility.ingress_date"
                          :placeholder="profileEligibility.computed_semester != null
                            ? t('profilePage.computedSemesterPlaceholder', { n: profileEligibility.computed_semester })
                            : t('profilePage.semesterOverridePlaceholder')"
                          data-testid="application-profile-semester"
                        >
                      </div>
                      <div class="col-md-6">
                        <label for="application-profile-credits-approved" class="form-label">{{ t('profilePage.creditsApproved') }} / {{ t('profilePage.creditsTotal') }}</label>
                        <div class="input-group">
                          <input
                            id="application-profile-credits-approved"
                            v-model.number="profileEligibility.credits_approved"
                            type="number"
                            min="0"
                            step="any"
                            class="form-control"
                            :aria-label="t('profilePage.creditsApproved')"
                            data-testid="application-profile-credits-approved"
                          >
                          <span class="input-group-text">/</span>
                          <input
                            id="application-profile-credits-total"
                            v-model.number="profileEligibility.credits_total"
                            type="number"
                            min="0.01"
                            step="any"
                            class="form-control"
                            :aria-label="t('profilePage.creditsTotal')"
                            data-testid="application-profile-credits-total"
                          >
                        </div>
                        <div v-if="eligibilityCreditsError" class="invalid-feedback d-block">{{ eligibilityCreditsError }}</div>
                        <div class="form-text">{{ t('profilePage.creditsHelp') }}</div>
                      </div>
                      <div class="col-md-6">
                        <label for="application-profile-credits" class="form-label">{{ t('profilePage.creditsPercentOptional') }} *</label>
                        <input
                          id="application-profile-credits"
                          v-model.number="profileEligibility.credits_approved_percent"
                          type="number"
                          min="0"
                          max="100"
                          step="0.01"
                          class="form-control"
                          :readonly="eligibilityCreditsAutoPercent != null"
                          required
                        >
                      </div>
                      <div class="col-md-6">
                        <label for="application-profile-grade-scale" class="form-label">{{ t('profilePage.gradeScale') }} *</label>
                        <select
                          id="application-profile-grade-scale"
                          v-model="profileEligibility.grade_scale"
                          class="form-select"
                          :disabled="eligibilityScalePolicy.locked"
                          data-testid="application-profile-grade-scale"
                          required
                        >
                          <option value="">{{ t('profilePage.selectOption') }}</option>
                          <option v-for="scale in gradeScales" :key="scale.id" :value="scale.id">{{ scale.name }}</option>
                        </select>
                        <div v-if="eligibilityScalePolicy.locked" class="form-text" data-testid="application-profile-grade-scale-locked">
                          <i class="bi bi-lock me-1" aria-hidden="true"></i>{{ t('profilePage.gradeScaleLocked') }}
                        </div>
                      </div>
                      <div class="col-md-6">
                        <label for="application-profile-gpa" class="form-label">{{ t('profilePage.gpaLabel') }} *</label>
                        <input
                          id="application-profile-gpa"
                          v-model.number="profileEligibility.gpa"
                          type="number"
                          :min="eligibilityPromedioBounds.min"
                          :max="eligibilityPromedioBounds.max ?? undefined"
                          :step="eligibilityPromedioBounds.step"
                          class="form-control"
                          :disabled="!profileEligibility.grade_scale"
                          :placeholder="profileEligibility.grade_scale ? '' : t('profilePage.gpaSelectScaleFirst')"
                          data-testid="application-profile-gpa"
                          required
                        >
                      </div>
                      <div class="col-md-6">
                        <label for="application-profile-language" class="form-label">{{ t('profilePage.primaryLanguage') }} *</label>
                        <SearchableSelect
                          id="application-profile-language"
                          v-model="profileEligibility.language"
                          :options="spokenLanguageOptions"
                          :placeholder="t('profilePage.languagePlaceholder')"
                        />
                      </div>
                      <div class="col-md-6">
                        <label for="application-profile-language-level" class="form-label">{{ t('profilePage.primaryLevelLabel') }}</label>
                        <select
                          id="application-profile-language-level"
                          v-model="profileEligibility.language_level"
                          class="form-select"
                          data-testid="application-profile-language-level"
                        >
                          <option value="">{{ t('profilePage.selectOption') }}</option>
                          <option v-for="level in ['A1', 'A2', 'B1', 'B2', 'C1', 'C2']" :key="level" :value="level">{{ level }}</option>
                        </select>
                      </div>
                    </div>
                    <div v-if="profileEligibilityError" class="alert alert-danger mt-3 mb-0" role="alert">
                      {{ profileEligibilityError }}
                    </div>
                  </div>
                </div>

                <!-- Program Selection -->
                <div class="mb-4" data-tour="application-form-program">
                  <label for="program" class="form-label">
                    {{ t('applicationFormPage.programLabel') }} <span class="text-danger">*</span>
                  </label>
                  <select
                    id="program"
                    v-model="form.program"
                    class="form-select"
                    :class="{ 'is-invalid': programIssueMessages.length || errors.program }"
                    :aria-invalid="programIssueMessages.length ? 'true' : 'false'"
                    :aria-describedby="programIssueMessages.length ? 'application-form-program-feedback' : undefined"
                    required
                    :disabled="isEditMode"
                    data-testid="program-select"
                  >
                    <option value="">{{ t('applicationFormPage.selectProgram') }}</option>
                    <option v-for="program in programs" :key="program.id" :value="program.id">
                      {{ program.name }}
                    </option>
                  </select>
                  <TesterEligibilityOverview v-if="!isEditMode" />
                  <CompactFilterBar
                    v-if="!isEditMode"
                    class="mt-3"
                    embedded
                    :sticky="false"
                    test-id="program-filters"
                    :clear-label="t('applicationFormPage.clearFilters')"
                    :toggle-label="t('applicationFormPage.filterPrograms')"
                    @clear="clearProgramFilters"
                  >
                    <template #advanced>
                      <div class="row g-2">
                        <div class="col-md-6">
                          <label class="form-label small mb-0" for="program-filter-search">{{ t('applicationFormPage.search') }}</label>
                          <input
                            id="program-filter-search"
                            v-model="programFilters.search"
                            type="search"
                            class="form-control form-control-sm"
                            :placeholder="t('applicationFormPage.programSearchPlaceholder')"
                            autocomplete="off"
                          >
                        </div>
                        <div class="col-md-6">
                          <label class="form-label small mb-0" for="program-filter-ordering">{{ t('applicationFormPage.sortBy') }}</label>
                          <select
                            id="program-filter-ordering"
                            v-model="programFilters.ordering"
                            class="form-select form-select-sm"
                          >
                            <option value="name">{{ t('applicationFormPage.sortNameAZ') }}</option>
                            <option value="-start_date">{{ t('applicationFormPage.sortStartNewest') }}</option>
                            <option value="start_date">{{ t('applicationFormPage.sortStartSoonest') }}</option>
                            <option value="-end_date">{{ t('applicationFormPage.sortEndLatest') }}</option>
                          </select>
                        </div>
                        <div class="col-md-6">
                          <label class="form-label small mb-0" for="program-filter-language">{{ t('applicationFormPage.requiredLanguage') }}</label>
                          <input
                            id="program-filter-language"
                            v-model="programFilters.required_language"
                            type="text"
                            class="form-control form-control-sm"
                            :placeholder="t('applicationFormPage.languagePlaceholder')"
                            autocomplete="off"
                          >
                        </div>
                        <div class="col-md-6">
                          <label class="form-label small mb-0" for="program-filter-cefr">{{ t('applicationFormPage.minLanguageLevel') }}</label>
                          <select
                            id="program-filter-cefr"
                            v-model="programFilters.min_language_level"
                            class="form-select form-select-sm"
                          >
                            <option value="">{{ t('applicationFormPage.any') }}</option>
                            <option value="A1">A1</option>
                            <option value="A2">A2</option>
                            <option value="B1">B1</option>
                            <option value="B2">B2</option>
                            <option value="C1">C1</option>
                            <option value="C2">C2</option>
                          </select>
                        </div>
                        <div class="col-md-6">
                          <label class="form-label small mb-0" for="program-filter-start-after">{{ t('applicationFormPage.programStartsAfter') }}</label>
                          <input
                            id="program-filter-start-after"
                            v-model="programFilters.start_date_after"
                            type="date"
                            class="form-control form-control-sm"
                          >
                        </div>
                        <div class="col-md-6">
                          <label class="form-label small mb-0" for="program-filter-start-before">{{ t('applicationFormPage.programStartsBefore') }}</label>
                          <input
                            id="program-filter-start-before"
                            v-model="programFilters.start_date_before"
                            type="date"
                            class="form-control form-control-sm"
                          >
                        </div>
                        <div class="col-md-6">
                          <label class="form-label small mb-0" for="program-filter-gpa">{{ t('applicationFormPage.myGpa') }}</label>
                          <input
                            id="program-filter-gpa"
                            v-model="programFilters.min_gpa_max"
                            type="number"
                            step="0.1"
                            min="0"
                            max="4"
                            class="form-control form-control-sm"
                            :placeholder="t('applicationFormPage.gpaPlaceholder')"
                          >
                        </div>
                        <div class="col-md-6 d-flex align-items-end">
                          <div class="form-check mb-0">
                            <input
                              id="program-filter-accepting"
                              v-model="programFilters.accepting_applications"
                              class="form-check-input"
                              type="checkbox"
                            >
                            <label class="form-check-label small" for="program-filter-accepting">
                              {{ t('applicationFormPage.acceptingNow') }}
                            </label>
                          </div>
                        </div>
                      </div>
                      <p v-if="programsLoading" class="small text-muted mb-0 mt-2" data-testid="programs-filter-loading">
                        {{ t('applicationFormPage.updatingProgramList') }}
                      </p>
                      <p v-else class="small text-muted mb-0 mt-2">
                        {{
                          programs.length === 1
                            ? t('applicationFormPage.programsMatchOne')
                            : t('applicationFormPage.programsMatchMany', { n: programs.length })
                        }}
                      </p>
                    </template>
                    <template #presets>
                        <div class="d-flex flex-wrap align-items-end gap-2 mb-2">
                          <div class="flex-grow-1 seim-min-w-filter">
                            <label class="form-label small text-muted mb-1">{{ t('applicationFormPage.savePresetLabel') }}</label>
                            <div class="input-group input-group-sm">
                              <input
                                v-model="newPresetName"
                                type="text"
                                class="form-control"
                                :placeholder="t('applicationFormPage.presetNamePlaceholder')"
                                data-testid="program-filter-preset-name"
                              >
                              <button
                                type="button"
                                class="btn btn-outline-primary"
                                :disabled="!newPresetName.trim() || presetsLoading"
                                data-testid="program-filter-preset-save"
                                @click="saveProgramFilterPreset"
                              >
                                {{ t('applicationFormPage.save') }}
                              </button>
                            </div>
                          </div>
                          <div class="form-check mb-1">
                            <input
                              id="program-preset-default"
                              v-model="saveAsDefault"
                              class="form-check-input"
                              type="checkbox"
                            >
                            <label class="form-check-label small" for="program-preset-default">
                              {{ t('applicationFormPage.defaultNewApplication') }}
                            </label>
                          </div>
                        </div>
                        <div v-if="savedPresets.length" class="small">
                          <span class="text-muted me-2">{{ t('applicationFormPage.savedPresetsPrefix') }}</span>
                          <span
                            v-for="p in savedPresets"
                            :key="p.id"
                            class="d-inline-flex align-items-center gap-1 me-3 mb-1"
                          >
                            <button
                              type="button"
                              class="btn btn-link btn-sm p-0"
                              data-testid="program-filter-preset-apply"
                              @click="applyProgramFilterPreset(p)"
                            >
                              {{ p.name }}
                            </button>
                            <i
                              v-if="p.is_default"
                              class="bi bi-star-fill text-warning"
                              :title="t('applicationFormPage.defaultPresetTitle')"
                              :aria-label="t('applicationFormPage.defaultPresetAria')"
                            />
                            <button
                              v-else
                              type="button"
                              class="btn btn-link btn-sm p-0 text-secondary"
                              :title="t('applicationFormPage.setDefaultTitle')"
                              :aria-label="t('applicationFormPage.setDefaultAria')"
                              @click="setDefaultPreset(p)"
                            >
                              <i class="bi bi-star" />
                            </button>
                            <button
                              type="button"
                              class="btn btn-link btn-sm p-0 text-danger"
                              :title="t('applicationFormPage.removePresetTitle')"
                              :aria-label="t('applicationFormPage.removePresetAria')"
                              @click="deletePreset(p)"
                            >
                              <i class="bi bi-trash" />
                            </button>
                          </span>
                        </div>
                    </template>
                  </CompactFilterBar>
                  <div
                    v-if="programIssueMessages.length"
                    id="application-form-program-feedback"
                    ref="eligibilityAlertRef"
                    class="alert alert-danger mt-2 mb-0"
                    role="alert"
                    aria-live="assertive"
                    data-testid="eligibility-alert"
                  >
                    <h6 class="alert-heading mb-2">
                      <i class="bi bi-exclamation-triangle-fill me-2"></i>{{ t('applicationFormPage.eligibilityHeading') }}
                    </h6>
                    <EligibilityFixList :items="eligibilityFixDisplayItems" />
                  </div>
                  <div v-else class="form-text">
                    {{ isEditMode ? t('applicationFormPage.programHelpEdit') : t('applicationFormPage.programHelpNew') }}
                  </div>
                </div>

                <!-- Host destination cascade -->
                <div
                  v-if="form.program"
                  class="mb-4"
                  data-testid="host-destination-section"
                >
                  <h5 class="mb-3">
                    <i class="bi bi-geo-alt me-2"></i>{{ t('applicationFormPage.hostDestinationTitle') }}
                  </h5>
                  <p v-if="hostDestinationConfigured" class="text-muted small">{{ t('applicationFormPage.hostDestinationHelp') }}</p>
                  <div
                    v-if="hostInstitutionsLoading"
                    class="form-text"
                    data-testid="host-institutions-loading"
                  >
                    {{ t('applicationFormPage.loadingHostInstitutions') }}
                  </div>
                  <div
                    v-else-if="!hostDestinationConfigured"
                    class="alert alert-secondary"
                    role="status"
                    data-testid="host-destination-unconfigured"
                  >
                    {{ t('applicationFormPage.noHostInstitutions') }}
                  </div>
                  <div v-else class="row g-3">
                    <div class="col-md-12">
                      <label for="host-institution" class="form-label">
                        {{ t('applicationFormPage.hostInstitutionLabel') }}
                        <span v-if="hostDestinationRequired" class="text-danger">*</span>
                      </label>
                      <input
                        v-if="hostInstitutionUsesFreeText"
                        id="host-institution"
                        v-model="form.host_institution_text"
                        type="text"
                        class="form-control"
                        :class="{ 'is-invalid': errors.host_institution || errors.host_institution_text }"
                        :placeholder="t('applicationFormPage.hostInstitutionFreeTextPlaceholder')"
                        data-testid="host-institution-input"
                        maxlength="255"
                        :required="hostDestinationRequired"
                      >
                      <template v-else>
                        <select
                          id="host-institution"
                          v-model="form.host_institution"
                          class="form-select"
                          :class="{ 'is-invalid': errors.host_institution }"
                          :disabled="hostInstitutionsLoading || (!hostInstitutions.length && hostDestinationMode === 'catalog')"
                          data-testid="host-institution-select"
                        >
                          <option value="">{{ t('applicationFormPage.selectHostInstitution') }}</option>
                          <option
                            v-for="inst in hostInstitutions"
                            :key="inst.id"
                            :value="inst.id"
                          >
                            {{ inst.country ? `${inst.name} (${inst.country})` : inst.name }}
                          </option>
                          <option
                            v-if="hostDestinationMode === 'either'"
                            :value="HOST_DEST_NOT_LISTED"
                          >
                            {{ t('applicationFormPage.hostDestinationNotListed') }}
                          </option>
                        </select>
                        <input
                          v-if="hostInstitutionNotListed"
                          v-model="form.host_institution_text"
                          type="text"
                          class="form-control mt-2"
                          :class="{ 'is-invalid': errors.host_institution || errors.host_institution_text }"
                          :placeholder="t('applicationFormPage.hostInstitutionFreeTextPlaceholder')"
                          data-testid="host-institution-input"
                          maxlength="255"
                          :required="hostDestinationRequired"
                        >
                      </template>
                      <div v-if="errors.host_institution || errors.host_institution_text" class="invalid-feedback d-block">
                        {{ flattenFieldMessages(errors.host_institution || errors.host_institution_text).join(' ') }}
                      </div>
                    </div>
                    <div class="col-md-6">
                      <label for="host-school" class="form-label">
                        {{ t('applicationFormPage.hostSchoolLabel') }}
                        <span v-if="hostDestinationRequired" class="text-danger">*</span>
                      </label>
                      <input
                        v-if="hostSchoolNeedsFreeText"
                        id="host-school"
                        v-model="form.host_school_name"
                        type="text"
                        class="form-control"
                        :class="{ 'is-invalid': errors.host_school || errors.host_school_name || errors.host_school_text }"
                        :placeholder="t('applicationFormPage.hostSchoolFreeTextPlaceholder')"
                        data-testid="host-school-input"
                        maxlength="255"
                        :required="hostDestinationRequired"
                      >
                      <select
                        v-else
                        id="host-school"
                        v-model="form.host_school"
                        class="form-select"
                        :class="{ 'is-invalid': errors.host_school }"
                        :disabled="!form.host_institution || hostSchoolsLoading || (!hostSchools.length && hostDestinationMode === 'catalog')"
                        data-testid="host-school-select"
                      >
                        <option value="">{{ t('applicationFormPage.selectHostSchool') }}</option>
                        <option v-for="school in hostSchools" :key="school.id" :value="school.id">
                          {{ school.name }}
                        </option>
                        <option
                          v-if="hostDestinationMode === 'either'"
                          :value="HOST_DEST_NOT_LISTED"
                        >
                          {{ t('applicationFormPage.hostDestinationNotListed') }}
                        </option>
                      </select>
                      <div v-if="hostSchoolNeedsFreeText" class="form-text">
                        {{ t('applicationFormPage.hostSchoolFreeTextHelp') }}
                      </div>
                      <div v-if="hostSchoolsLoading" class="form-text">
                        {{ t('applicationFormPage.loadingHostSchools') }}
                      </div>
                      <div v-if="errors.host_school || errors.host_school_name || errors.host_school_text" class="invalid-feedback d-block">
                        {{ flattenFieldMessages(errors.host_school || errors.host_school_name || errors.host_school_text).join(' ') }}
                      </div>
                    </div>
                    <div class="col-md-6">
                      <label for="host-academic-program" class="form-label">
                        {{ t('applicationFormPage.hostAcademicProgramLabel') }}
                        <span v-if="hostDestinationRequired" class="text-danger">*</span>
                      </label>
                      <input
                        v-if="hostAcademicProgramNeedsFreeText"
                        id="host-academic-program"
                        v-model="form.host_academic_program_name"
                        type="text"
                        class="form-control"
                        :class="{ 'is-invalid': errors.host_academic_program || errors.host_academic_program_name || errors.host_academic_program_text }"
                        :placeholder="t('applicationFormPage.hostAcademicProgramFreeTextPlaceholder')"
                        data-testid="host-academic-program-input"
                        maxlength="255"
                        :disabled="hostDestinationMode === 'catalog' && !form.host_institution && !hostSchoolNeedsFreeText"
                        :required="hostDestinationRequired"
                      >
                      <select
                        v-else
                        id="host-academic-program"
                        v-model="form.host_academic_program"
                        class="form-select"
                        :class="{ 'is-invalid': errors.host_academic_program }"
                        :disabled="!form.host_school || hostAcademicProgramsLoading || (!hostAcademicPrograms.length && hostDestinationMode === 'catalog')"
                        data-testid="host-academic-program-select"
                      >
                        <option value="">{{ t('applicationFormPage.selectHostAcademicProgram') }}</option>
                        <option
                          v-for="ap in hostAcademicPrograms"
                          :key="ap.id"
                          :value="ap.id"
                        >
                          {{ ap.code ? `${ap.name} (${ap.code})` : ap.name }}
                        </option>
                        <option
                          v-if="hostDestinationMode === 'either'"
                          :value="HOST_DEST_NOT_LISTED"
                        >
                          {{ t('applicationFormPage.hostDestinationNotListed') }}
                        </option>
                      </select>
                      <div v-if="hostAcademicProgramNeedsFreeText" class="form-text">
                        {{ t('applicationFormPage.hostAcademicProgramFreeTextHelp') }}
                      </div>
                      <div v-if="hostAcademicProgramsLoading" class="form-text">
                        {{ t('applicationFormPage.loadingHostAcademicPrograms') }}
                      </div>
                      <div v-if="errors.host_academic_program || errors.host_academic_program_name || errors.host_academic_program_text" class="invalid-feedback d-block">
                        {{ flattenFieldMessages(errors.host_academic_program || errors.host_academic_program_name || errors.host_academic_program_text).join(' ') }}
                      </div>
                    </div>
                  </div>
                </div>

                <!-- Optional subjects (Asignaturas) — skip allowed -->
                <div
                  v-if="form.program && form.host_institution"
                  class="mb-4"
                >
                  <ApplicationSubjectsPanel
                    :application-id="isEditMode ? route.params.id : ''"
                    :application-status="applicationStatus"
                    :host-institution-id="form.host_institution"
                    :is-coordinator="isCoordinator || isAdmin"
                  />
                </div>

                <!-- Selected Program Info -->
                <div v-if="selectedProgram" class="alert alert-info mb-4">
                  <h6 class="alert-heading">
                    <i class="bi bi-info-circle me-2"></i>{{ t('applicationFormPage.programInformation') }}
                  </h6>
                  <p class="mb-2"><strong>{{ selectedProgram.name }}</strong></p>
                  <p class="small mb-2">{{ selectedProgram.description }}</p>
                  <div class="row small">
                    <div class="col-md-6">
                      <strong>{{ t('applicationFormPage.startDate') }}:</strong> {{ formatDate(selectedProgram.start_date) }}
                    </div>
                    <div class="col-md-6">
                      <strong>{{ t('applicationFormPage.endDate') }}:</strong> {{ formatDate(selectedProgram.end_date) }}
                    </div>
                  </div>
                  <div
                    v-if="selectedProgram.application_open_date || selectedProgram.application_deadline"
                    class="row small mt-2"
                  >
                    <div class="col-md-6" v-if="selectedProgram.application_open_date">
                      <strong>{{ t('applicationFormPage.applicationsOpen') }}:</strong> {{ formatDate(selectedProgram.application_open_date) }}
                    </div>
                    <div class="col-md-6" v-if="selectedProgram.application_deadline">
                      <strong>{{ t('applicationFormPage.applyBy') }}:</strong> {{ formatDate(selectedProgram.application_deadline) }}
                    </div>
                  </div>
                  <div v-if="selectedProgram.min_gpa" class="mt-2 small">
                    <strong>{{ t('applicationFormPage.requirements') }}:</strong> {{ t('applicationFormPage.minGpa') }}: {{ selectedProgram.min_gpa }}
                    <span v-if="selectedProgram.required_language">
                      | {{ selectedProgram.required_language }} ({{ selectedProgram.min_language_level }})
                    </span>
                  </div>
                  <div
                    v-if="selectedProgram.enrollment_capacity != null && selectedProgram.enrollment_capacity !== undefined"
                    class="mt-2 small"
                  >
                    <strong>{{ t('applicationFormPage.enrollment') }}:</strong>
                    {{
                      t('applicationFormPage.seatHoldingApps', {
                        occupied: selectedProgram.enrollment_seats_occupied ?? 0,
                        capacity: selectedProgram.enrollment_capacity,
                      })
                    }}
                    <span v-if="(selectedProgram.enrollment_slots_remaining ?? 0) === 0">
                      <span v-if="selectedProgram.waitlist_when_full" class="text-warning">
                        {{ t('applicationFormPage.waitlistWhenFull') }}
                      </span>
                      <span v-else class="text-danger">{{ t('applicationFormPage.programFull') }}</span>
                    </span>
                  </div>
                </div>

                <div
                  v-if="applicationWindowState && !applicationWindowState.canApply && !isEditMode"
                  class="alert mb-4"
                  :class="applicationWindowState.reason === 'not_open_yet' ? 'alert-info' : 'alert-warning'"
                  data-testid="application-window-alert"
                >
                  <h6 class="alert-heading mb-2">
                    <i class="bi bi-clock-history me-2"></i>{{ t('applicationFormPage.windowUnavailable') }}
                  </h6>
                  <p class="mb-0">{{ applicationWindowState.message }}</p>
                </div>

                <!-- Dynamic Program Form -->
                <div v-if="dynamicFormLoading" class="alert alert-light border mb-4" data-testid="dynamic-form-loading">
                  <div class="d-flex align-items-center">
                    <span class="spinner-border spinner-border-sm text-primary me-2" aria-hidden="true"></span>
                    <span>{{ t('applicationFormPage.loadingDynamicQuestions') }}</span>
                  </div>
                </div>

                <div v-else-if="dynamicFormLoadError" class="alert alert-warning mb-4" data-testid="dynamic-form-load-error">
                  {{ dynamicFormLoadError }}
                </div>

                <div
                  v-else-if="hasDynamicFields"
                  class="mb-4"
                  data-testid="dynamic-form-section"
                  data-tour="application-form-dynamic"
                >
                  <div class="d-flex align-items-center justify-content-between mb-3">
                    <div>
                      <h5 class="mb-1">{{ t('applicationFormPage.programQuestions') }}</h5>
                      <p v-if="dynamicForm.description" class="text-muted small mb-0">
                        {{ dynamicForm.description }}
                      </p>
                      <p v-if="isMultiStep" class="text-muted small mb-0 mt-1">
                        {{
                          t('applicationFormPage.stepProgress', {
                            current: currentStepIndex + 1,
                            total: visibleFormSteps.length,
                          })
                        }}
                        <span v-if="currentStepTitle"> — {{ currentStepTitle }}</span>
                      </p>
                    </div>
                    <span class="badge seim-surface-muted text-body border">
                      {{
                        visibleDynamicFields.length === 1
                          ? t('applicationFormPage.fieldCountOne', { n: visibleDynamicFields.length })
                          : t('applicationFormPage.fieldCountMany', { n: visibleDynamicFields.length })
                      }}
                      <span v-if="stepScopedDynamicFields.length">{{ t('applicationFormPage.stepFieldSep') }}{{ stepScopedDynamicFields.length }}</span>
                    </span>
                  </div>

                  <div v-if="isMultiStep" class="d-flex gap-2 mb-3">
                    <button
                      type="button"
                      class="btn btn-sm btn-outline-secondary"
                      :disabled="currentStepIndex === 0"
                      data-testid="dynamic-step-prev"
                      @click="goToPreviousStep"
                    >
                      <i class="bi bi-chevron-left me-1"></i>{{ t('applicationFormPage.back') }}
                    </button>
                  </div>

                  <div
                    v-for="field in visibleDynamicFields"
                    :key="field.name"
                    class="mb-4"
                  >
                    <label
                      :for="`dynamic-field-${field.name}`"
                      class="form-label"
                    >
                      {{ field.label }}
                      <span v-if="field.required" class="text-danger">*</span>
                    </label>

                    <textarea
                      v-if="isTextareaField(field)"
                      :id="`dynamic-field-${field.name}`"
                      v-model="dynamicFormValues[field.name]"
                      class="form-control"
                      :class="{ 'is-invalid': dynamicFieldErrors[field.name] }"
                      :rows="getTextareaRows(field)"
                      :placeholder="getFieldPlaceholder(field)"
                      :required="field.required"
                      :data-testid="`dynamic-field-${field.name}`"
                    ></textarea>

                    <select
                      v-else-if="isSelectField(field)"
                      :id="`dynamic-field-${field.name}`"
                      v-model="dynamicFormValues[field.name]"
                      class="form-select"
                      :class="{ 'is-invalid': dynamicFieldErrors[field.name] }"
                      :required="field.required"
                      :data-testid="`dynamic-field-${field.name}`"
                    >
                      <option value="">{{ t('applicationFormPage.selectOption') }}</option>
                      <option
                        v-for="option in getFieldOptions(field)"
                        :key="option"
                        :value="option"
                      >
                        {{ option }}
                      </option>
                    </select>

                    <div
                      v-else-if="isArrayField(field)"
                      class="border rounded p-3"
                      :class="{ 'border-danger': dynamicFieldErrors[field.name] }"
                      :data-testid="`dynamic-field-${field.name}`"
                    >
                      <div
                        v-for="option in getFieldOptions(field)"
                        :key="option"
                        class="form-check"
                      >
                        <input
                          :id="`dynamic-field-${field.name}-${option}`"
                          v-model="dynamicFormValues[field.name]"
                          class="form-check-input"
                          type="checkbox"
                          :value="option"
                        />
                        <label
                          class="form-check-label"
                          :for="`dynamic-field-${field.name}-${option}`"
                        >
                          {{ option }}
                        </label>
                      </div>
                    </div>

                    <div
                      v-else-if="isBooleanField(field)"
                      class="form-check"
                    >
                      <input
                        :id="`dynamic-field-${field.name}`"
                        v-model="dynamicFormValues[field.name]"
                        class="form-check-input"
                        type="checkbox"
                        :data-testid="`dynamic-field-${field.name}`"
                      />
                      <label
                        class="form-check-label"
                        :for="`dynamic-field-${field.name}`"
                      >
                        {{ field.description || t('applicationFormPage.booleanYes') }}
                      </label>
                    </div>

                    <input
                      v-else-if="isNumericField(field)"
                      :id="`dynamic-field-${field.name}`"
                      v-model.number="dynamicFormValues[field.name]"
                      class="form-control"
                      :class="{ 'is-invalid': dynamicFieldErrors[field.name] }"
                      :type="getInputType(field)"
                      :min="field.config.minimum"
                      :max="field.config.maximum"
                      :placeholder="getFieldPlaceholder(field)"
                      :required="field.required"
                      :data-testid="`dynamic-field-${field.name}`"
                    />

                    <input
                      v-else
                      :id="`dynamic-field-${field.name}`"
                      v-model="dynamicFormValues[field.name]"
                      class="form-control"
                      :class="{ 'is-invalid': dynamicFieldErrors[field.name] }"
                      :type="getInputType(field)"
                      :placeholder="getFieldPlaceholder(field)"
                      :required="field.required"
                      :data-testid="`dynamic-field-${field.name}`"
                    />

                    <div v-if="dynamicFieldErrors[field.name]" class="invalid-feedback d-block">
                      {{ dynamicFieldErrors[field.name] }}
                    </div>
                    <div v-else-if="field.description && !isBooleanField(field)" class="form-text">
                      {{ field.description }}
                    </div>
                  </div>

                  <div
                    v-if="isMultiStep && hasCurrentStepDocumentRequirements"
                    class="alert alert-light border mb-0 mt-4"
                    data-testid="dynamic-step-documents"
                  >
                    <h6 class="small fw-semibold mb-2">
                      <i class="bi bi-file-earmark-arrow-up me-1"></i>{{ t('applicationFormPage.documentsThisStep') }}
                    </h6>
                    <p class="small text-muted mb-2 mb-md-3">
                      {{ t('applicationFormPage.documentsStepHint') }}
                    </p>
                    <ul class="list-group list-group-flush small mb-3 border rounded">
                      <li
                        v-for="row in currentStepDocumentTypesDisplay"
                        :key="row.id"
                        class="list-group-item px-3 py-2"
                      >
                        <div class="d-flex justify-content-between align-items-start gap-2">
                          <div>
                            <span>{{ row.name }}</span>
                            <p v-if="row.instructions" class="small text-muted mb-0 mt-1">{{ row.instructions }}</p>
                          </div>
                          <div class="d-flex align-items-center gap-2">
                            <span :class="documentStepStatusClass(row.status)">
                              {{ documentStepStatusLabel(row.status) }}
                            </span>
                            <button
                              v-if="row.has_template && isEditMode && route.params.id && row.status !== 'approved'"
                              type="button"
                              class="btn btn-sm btn-outline-secondary"
                              data-testid="download-step-template"
                              @click="downloadStepTemplate(row)"
                            >
                              {{ t('applicationFormPage.downloadTemplate') }}
                            </button>
                          </div>
                        </div>
                      </li>
                    </ul>
                    <router-link
                      v-if="isEditMode && route.params.id"
                      :to="{ name: 'ApplicationDetail', params: { id: route.params.id } }"
                      class="btn btn-sm btn-outline-primary"
                    >
                      <i class="bi bi-folder2-open me-1"></i>{{ t('applicationFormPage.openApplicationDocs') }}
                    </router-link>
                    <p v-else class="small text-muted mb-0">
                      {{ t('applicationFormPage.saveOnceForDocs') }}
                    </p>
                  </div>
                </div>

                <div v-else-if="selectedProgram" class="alert alert-light border mb-4" data-testid="dynamic-form-empty">
                  {{ t('applicationFormPage.noDynamicQuestions') }}
                </div>

                <div v-if="dynamicFormErrors.length" class="alert alert-danger">
                  <h6 class="alert-heading">{{ t('applicationFormPage.validationFailedHeading') }}</h6>
                  <ul class="mb-0 ps-3">
                    <li v-for="(message, index) in dynamicFormErrors" :key="index">{{ message }}</li>
                  </ul>
                </div>

                <!-- Other field errors -->
                <div
                  v-if="otherErrors.length"
                  ref="otherFieldErrorsRef"
                  class="alert alert-danger"
                  role="alert"
                  aria-live="assertive"
                  data-testid="other-field-errors"
                >
                  <h6 class="alert-heading">{{ t('applicationFormPage.fixFollowingHeading') }}</h6>
                  <ul class="mb-0 ps-3">
                    <li v-for="(text, i) in otherErrors" :key="i">{{ text }}</li>
                  </ul>
                </div>

                <!-- Actions -->
                <div class="d-flex justify-content-between" data-tour="application-form-actions">
                  <router-link :to="{ name: 'Applications' }" class="btn btn-outline-secondary" data-testid="cancel-link">
                    <i class="bi bi-x-circle me-2"></i>{{ t('applicationFormPage.cancel') }}
                  </router-link>
                  <div>
                    <button
                      type="button"
                      class="btn btn-outline-primary me-2"
                      @click="saveDraft"
                      :disabled="submitting || !form.program || dynamicFormLoading || createBlockedByWindow"
                      data-testid="save-draft-btn"
                    >
                      <i class="bi bi-save me-2"></i>{{ t('applicationFormPage.saveDraft') }}
                    </button>
                    <button
                      type="submit"
                      class="btn btn-primary"
                      :disabled="submitting || !form.program || dynamicFormLoading || createBlockedByWindow"
                      data-testid="create-application-btn"
                    >
                      <span v-if="submitting">
                        <span class="spinner-border spinner-border-sm me-2"></span>
                        {{ isEditMode ? t('applicationFormPage.submitUpdating') : t('applicationFormPage.submitCreating') }}
                      </span>
                      <span v-else>
                        <i class="bi bi-check-circle me-2"></i>
                        <template v-if="isMultiStep && !isLastStep">
                          {{ t('applicationFormPage.saveContinue') }}
                        </template>
                        <template v-else>
                          {{ isEditMode ? t('applicationFormPage.updateApplication') : t('applicationFormPage.createApplication') }}
                        </template>
                      </span>
                    </button>
                  </div>
                </div>
              </form>
            </div>
          </div>
        </div>

        <!-- Sidebar -->
        <div class="col-lg-4">
          <!-- Tips -->
          <div class="card mb-4">
            <div class="card-header">
              <h6 class="mb-0"><i class="bi bi-lightbulb me-2"></i>{{ t('applicationFormPage.tipsTitle') }}</h6>
            </div>
            <div class="card-body">
              <ul class="small mb-0">
                <li>{{ t('applicationFormPage.tip1') }}</li>
                <li>{{ t('applicationFormPage.tip2') }}</li>
                <li>{{ t('applicationFormPage.tip3') }}</li>
                <li>{{ t('applicationFormPage.tip4') }}</li>
                <li>{{ t('applicationFormPage.tip5') }}</li>
              </ul>
            </div>
          </div>

          <!-- Program Requirements -->
          <div v-if="selectedProgram" class="card">
            <div class="card-header">
              <h6 class="mb-0"><i class="bi bi-clipboard-check me-2"></i>{{ t('applicationFormPage.requirementsTitle') }}</h6>
            </div>
            <div class="card-body">
              <div class="mb-3">
                <label class="text-muted small">{{ t('applicationFormPage.minimumGpa') }}</label>
                <p class="fw-bold">{{ selectedProgram.min_gpa || t('applicationFormPage.none') }}</p>
              </div>
              <div v-if="selectedProgram.application_open_date || selectedProgram.application_deadline" class="mb-3">
                <label class="text-muted small">{{ t('applicationFormPage.applicationWindow') }}</label>
                <p class="fw-bold mb-1">
                  <span v-if="selectedProgram.application_open_date">
                    {{ t('applicationFormPage.opens') }} {{ formatDate(selectedProgram.application_open_date) }}
                  </span>
                  <span v-if="selectedProgram.application_open_date && selectedProgram.application_deadline">
                    <br>
                  </span>
                  <span v-if="selectedProgram.application_deadline">
                    {{ t('applicationFormPage.closes') }} {{ formatDate(selectedProgram.application_deadline) }}
                  </span>
                </p>
                <p v-if="applicationWindowState" class="small text-muted mb-0">
                  {{ applicationWindowState.message }}
                </p>
              </div>
              <div v-if="selectedProgram.required_language" class="mb-3">
                <label class="text-muted small">{{ t('applicationFormPage.language') }}</label>
                <p class="fw-bold">
                  {{ selectedProgram.required_language }}
                  <span class="badge bg-secondary">{{ selectedProgram.min_language_level }}</span>
                </p>
              </div>
              <div class="mb-3">
                <label class="text-muted small">{{ t('applicationFormPage.duration') }}</label>
                <p class="fw-bold">
                  {{ calculateDuration(selectedProgram.start_date, selectedProgram.end_date) }}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </PageStateShell>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useToast } from '@/composables/useToast'
import { useStaffSavedPresets } from '@/composables/useStaffSavedPresets'
import {
  APPLICATION_PROGRAM_FILTER_SEARCH_TYPE,
  serializeApplicationProgramFilters,
  deserializeApplicationProgramFilters,
} from '@/utils/applicationProgramFilterPresets'
import { fieldMeetsVisibleWhen, stepMeetsVisibleWhen } from '@/utils/dynamicFormVisibility'
import {
  eligibilityFailureMessages,
  eligibilityFixActionKey,
  eligibilityFixItems,
  eligibilityFixLink,
} from '@/utils/eligibilityMessages'
import { useAuthStore } from '@/stores/auth'
import api from '@/services/api'
import { flattenFieldMessages } from '@/utils/apiErrors'
import { unwrapPaginatedResults } from '@/utils/apiList'
import { filenameFromContentDisposition } from '@/utils/documentApi'
import {
  applyServerValidationErrors,
  catalogId,
  HOST_DEST_NOT_LISTED,
  isIncompleteProfileError,
  useHostDestinations,
} from '@/composables/useApplicationForm'
import ApplicationSubjectsPanel from '@/components/ApplicationSubjectsPanel.vue'
import PageHeader from '@/components/PageHeader.vue'
import PageBreadcrumb from '@/components/PageBreadcrumb.vue'
import PageStateShell from '@/components/State/PageStateShell.vue'
import CompactFilterBar from '@/components/CompactFilterBar.vue'
import EligibilityFixList from '@/components/EligibilityFixList.vue'
import TesterEligibilityOverview from '@/components/qa/TesterEligibilityOverview.vue'
import SearchableSelect from '@/components/SearchableSelect.vue'
import { spokenLanguageSelectOptions } from '@/utils/spokenLanguageOptions'
import { findScale, gradeScaleBounds, gradeScalePolicy } from '@/utils/gradeScale'
import { formatDate as formatCalendarDate, parseLocalDate } from '@/utils/formatters'

const route = useRoute()
const router = useRouter()
const { t, te, locale } = useI18n()
const { success, error: errorToast } = useToast()

const authStore = useAuthStore()
const { user: authUser, isAdmin, isCoordinator } = storeToRefs(authStore)

const {
  savedPresets,
  presetsLoading,
  newPresetName,
  saveAsDefault,
  loadPresets,
  savePreset: savePresetToApi,
  deletePreset,
  setDefaultPreset,
} = useStaffSavedPresets(APPLICATION_PROGRAM_FILTER_SEARCH_TYPE)

const isEditMode = computed(() => route.params.id !== undefined)
const loading = ref(true)
const loadingMessage = ref(t('applicationFormPage.loadingDefault'))
const submitting = ref(false)
const eligibilityRequired = ref(false)
const profileEligibilityError = ref('')
const gradeScales = ref([])
const spokenLanguages = ref([])
const spokenLanguageOptions = computed(() => spokenLanguageSelectOptions(spokenLanguages.value))
const profileEligibility = ref({
  gpa: null,
  grade_scale: '',
  language: '',
  language_level: '',
  ingress_date: '',
  current_semester: null,
  credits_approved_percent: null,
  credits_approved: null,
  credits_total: null,
  computed_semester: null,
})

const eligibilityScalePolicy = ref({ locked: false, defaultId: '', defaultName: '' })
const domainGradeScalePolicy = ref({ locked: false, defaultId: '', defaultName: '' })
const eligibilityPromedioBounds = computed(() => (
  gradeScaleBounds(findScale(gradeScales.value, profileEligibility.value.grade_scale))
))

function creditNumber(value) {
  if (value === '' || value == null) return null
  const n = Number(value)
  return Number.isNaN(n) ? null : n
}

const eligibilityCreditsError = computed(() => {
  const approved = creditNumber(profileEligibility.value.credits_approved)
  const total = creditNumber(profileEligibility.value.credits_total)
  if (total != null && total <= 0) return t('profilePage.creditsTotalPositive')
  if (approved != null && total != null && approved > total) return t('profilePage.creditsApprovedOverTotal')
  return ''
})

const eligibilityCreditsAutoPercent = computed(() => {
  const approved = creditNumber(profileEligibility.value.credits_approved)
  const total = creditNumber(profileEligibility.value.credits_total)
  if (approved == null || total == null || total <= 0 || approved > total) return null
  return Math.round((approved / total) * 10000) / 100
})

watch(eligibilityCreditsAutoPercent, (value) => {
  if (value != null) profileEligibility.value.credits_approved_percent = value
})

/** Match backend apply-start: ingress date OR current semester. */
function hasProfileSemester(values = profileEligibility.value) {
  if (values?.ingress_date) return true
  return values?.current_semester != null && values.current_semester !== ''
}

const hasProfileSemesterOverride = computed(() => (
  profileEligibility.value.current_semester != null
  && profileEligibility.value.current_semester !== ''
))

/** Soft-gate fields aligned with ``is_ready_to_apply`` eligibility keys (not language_level). */
function eligibilityFieldsMissing(values = profileEligibility.value) {
  return !values.gpa
    || !values.grade_scale
    || !String(values.language || '').trim()
    || values.credits_approved_percent == null
    || values.credits_approved_percent === ''
    || !hasProfileSemester(values)
}

const programs = ref([])
const programsLoading = ref(false)
const programFilters = ref({
  search: '',
  required_language: '',
  min_language_level: '',
  start_date_after: '',
  start_date_before: '',
  min_gpa_max: '',
  accepting_applications: false,
  ordering: 'name',
})
let programFilterDebounce = null
let suppressProgramFilterWatch = false

const form = ref({
  program: '',
  host_institution: '',
  host_school: '',
  host_academic_program: '',
  host_institution_text: '',
  host_school_name: '',
  host_school_text: '',
  host_academic_program_name: '',
  host_academic_program_text: '',
})
const selectedProgram = computed(() => {
  if (!form.value.program) return null
  return programs.value.find(p => String(p.id) === String(form.value.program))
})
const {
  hostInstitutions,
  hostSchools,
  hostAcademicPrograms,
  hostInstitutionsLoading,
  hostSchoolsLoading,
  hostAcademicProgramsLoading,
  hostDestinationConfigured,
  hostDestinationMode,
  hostDestinationRequired,
  hostInstitutionUsesFreeText,
  hostInstitutionNotListed,
  hostSchoolNeedsFreeText,
  hostAcademicProgramNeedsFreeText,
  fetchHostInstitutions,
  fetchHostSchools,
  fetchHostAcademicPrograms,
  hostDestinationPayload,
} = useHostDestinations(form, selectedProgram)
const applicationStatus = ref('')
let suppressHostCascadeReset = false
/** For ``visible_when`` rules: ``has_assigned_coordinator`` (program id comes from ``form.program``). */
const applicationVisibilityContext = ref({
  has_assigned_coordinator: false,
})
const errors = ref({})
/** Payload from `GET /api/programs/:id/check_eligibility/` when student is not yet eligible (draft save still allowed). */
const eligibilityPreviewPayload = ref(null)
let eligibilityCheckTimer = null
let eligibilityCheckSeq = 0
const eligibilityAlertRef = ref(null)
const otherFieldErrorsRef = ref(null)
const dynamicForm = ref({
  id: null,
  name: '',
  description: '',
  schema: {},
  ui_schema: {},
  required_fields: [],
  multi_step: false,
  steps: [],
})
const dynamicFormValues = ref({})
const dynamicFieldErrors = ref({})
const dynamicFormErrors = ref([])
const dynamicFormLoading = ref(false)
const dynamicFormLoadError = ref('')
const pendingDynamicResponses = ref(null)
const applicationDynamicLayout = ref(null)
const currentStepIndex = ref(0)

async function fetchActiveGradeScales() {
  try {
    const { data } = await api.get('/api/grades/scales/active/')
    return unwrapPaginatedResults(data)
  } catch {
    try {
      const { data } = await api.get('/grades/api/scales/active/')
      return unwrapPaginatedResults(data)
    } catch {
      return []
    }
  }
}

async function loadProfileGate() {
  let profile
  try {
    const { data } = await api.get('/api/accounts/profile/')
    profile = data
  } catch (err) {
    console.error('Failed to check profile readiness:', err)
    // Login/shell often already hydrated readiness; do not bounce ready students on a flaky GET.
    if (authStore.user?.is_ready_to_apply === true) {
      profile = { ...authStore.user, is_ready_to_apply: true }
    } else if (authStore.user?.is_ready_to_apply === false) {
      errorToast(t('applicationFormPage.profileRequiredToast'))
      await router.replace({ name: 'Profile', query: { next: route.fullPath } })
      return false
    } else {
      errorToast(t('applicationFormPage.profileLoadFailed'))
      await router.replace({ name: 'Profile', query: { next: route.fullPath } })
      return false
    }
  }

  if (profile.is_ready_to_apply === false) {
    errorToast(t('applicationFormPage.profileRequiredToast'))
    await router.replace({ name: 'Profile', query: { next: route.fullPath } })
    return false
  }

  try {
    const [scalesResult, langResult] = await Promise.allSettled([
      fetchActiveGradeScales(),
      api.get('/api/accounts/catalogs/spoken-languages/'),
    ])
    gradeScales.value = scalesResult.status === 'fulfilled' ? scalesResult.value : []
    spokenLanguages.value = langResult.status === 'fulfilled'
      ? unwrapPaginatedResults(langResult.value.data)
      : []
  } catch (err) {
    console.error('Failed to load apply-form catalogs:', err)
    gradeScales.value = []
    spokenLanguages.value = []
  }

  profileEligibility.value = {
    gpa: profile.gpa ?? null,
    grade_scale: catalogId(profile.grade_scale),
    language: profile.language ?? '',
    language_level: profile.language_level ?? '',
    ingress_date: profile.ingress_date || '',
    current_semester: profile.current_semester ?? null,
    credits_approved_percent: profile.credits_approved_percent ?? null,
    credits_approved: creditNumber(profile.credits_approved),
    credits_total: creditNumber(profile.credits_total),
    computed_semester: profile.computed_semester ?? null,
  }
  domainGradeScalePolicy.value = gradeScalePolicy(profile)
  applyProgramGradeScalePolicy()
  eligibilityRequired.value = eligibilityFieldsMissing(profileEligibility.value)
  return true
}

async function persistProfileEligibility() {
  if (!eligibilityRequired.value) return true
  profileEligibilityError.value = ''
  const values = profileEligibility.value
  if (eligibilityFieldsMissing(values)) {
    profileEligibilityError.value = t('applicationFormPage.profileEligibilityRequired')
    return false
  }
  if (eligibilityCreditsError.value) {
    profileEligibilityError.value = eligibilityCreditsError.value
    return false
  }
  try {
    const payload = {
      gpa: values.gpa,
      grade_scale: values.grade_scale,
      language: values.language.trim(),
      ingress_date: values.ingress_date || null,
      current_semester: values.current_semester === '' ? null : values.current_semester,
      credits_approved_percent: values.credits_approved_percent,
    }
    const approved = creditNumber(values.credits_approved)
    const total = creditNumber(values.credits_total)
    if (approved != null || total != null) {
      payload.credits_approved = approved
      payload.credits_total = total
    }
    if (values.language_level) {
      payload.language_level = values.language_level
    }
    const params = form.value.program ? { program: form.value.program } : undefined
    await api.patch('/api/accounts/profile/', payload, { params })
    eligibilityRequired.value = false
    await authStore.fetchUserProfile()
    if (!isEditMode.value) await fetchPrograms()
    return true
  } catch (err) {
    profileEligibilityError.value = flattenFieldMessages(err.response?.data).join(' ')
      || t('applicationFormPage.profileEligibilitySaveFailed')
    return false
  }
}

function applyProgramGradeScalePolicy() {
  const program = selectedProgram.value
  if (
    program
    && program.mobility_direction !== 'incoming'
    && program.default_grade_scale
  ) {
    eligibilityScalePolicy.value = {
      locked: Boolean(program.lock_grade_scale),
      defaultId: String(program.default_grade_scale),
      defaultName: program.default_grade_scale_name || '',
    }
  } else {
    eligibilityScalePolicy.value = { ...domainGradeScalePolicy.value }
  }
  const scalePolicy = eligibilityScalePolicy.value
  if (scalePolicy.defaultId && (scalePolicy.locked || !profileEligibility.value.grade_scale)) {
    const match = findScale(gradeScales.value, scalePolicy.defaultId)
    profileEligibility.value.grade_scale = match ? match.id : scalePolicy.defaultId
  }
}

const eligibilityPreviewMessages = computed(() => (
  eligibilityPreviewPayload.value ? eligibilityFailureMessages(eligibilityPreviewPayload.value, t) : []
))

/** Eligibility preview (API) + save validation on `program` / `non_field_errors`, deduped for assertive alert + `aria-describedby`. */
const programIssueMessages = computed(() => {
  const fromProg = flattenFieldMessages(errors.value?.program)
  const nf = errors.value?.non_field_errors
  const fromNf = flattenFieldMessages(nf)
  const merged = []
  for (const x of [...eligibilityPreviewMessages.value, ...fromProg, ...fromNf]) {
    if (x && !merged.includes(x)) merged.push(x)
  }
  return merged
})

const eligibilityFixDisplayItems = computed(() => {
  const fromApi = eligibilityFixItems(eligibilityPreviewPayload.value, t)
  const seen = new Set(fromApi.map((row) => row.message))
  const extras = programIssueMessages.value
    .filter((msg) => msg && !seen.has(msg))
    .map((message, index) => ({ key: `extra-${index}`, message, action: null }))
  return [...fromApi, ...extras].map((row) => {
    const to = eligibilityFixLink(row.action, {
      applicationId: isEditMode.value ? route.params.id : undefined,
      nextPath: route.fullPath,
    })
    const actionKey = eligibilityFixActionKey(row.action)
    return {
      ...row,
      to,
      actionLabel: actionKey ? t(actionKey) : '',
    }
  })
})

// Errors for other fields (exclude program and dynamic-form specific messages) as list of strings
const otherErrors = computed(() => {
  const list = []
  const omit = ['program', 'dynamic_form', 'non_field_errors']
  for (const [field, value] of Object.entries(errors.value || {})) {
    if (omit.includes(field)) continue
    const texts = Array.isArray(value) ? value : [value]
    list.push(...texts.map((txt) => (typeof txt === 'string' ? txt : `${field}: ${JSON.stringify(txt)}`)))
  }
  return list
})

const applicationWindowState = computed(() => {
  if (!selectedProgram.value) return null

  const fallbackOpen = selectedProgram.value.application_window_open
  const fallbackMessage = selectedProgram.value.application_window_message
  const openDate = parseDateOnly(selectedProgram.value.application_open_date)
  const deadline = parseDateOnly(selectedProgram.value.application_deadline)
  const today = startOfToday()

  if (openDate && today < openDate) {
    return {
      canApply: false,
      reason: 'not_open_yet',
      message: fallbackMessage || t('applicationFormPage.windowOpensOn', {
        date: formatDate(selectedProgram.value.application_open_date),
      }),
    }
  }

  if (deadline && today > deadline) {
    return {
      canApply: false,
      reason: 'closed',
      message: fallbackMessage || t('applicationFormPage.windowClosedOn', {
        date: formatDate(selectedProgram.value.application_deadline),
      }),
    }
  }

  if (openDate && deadline) {
    return {
      canApply: true,
      reason: 'open',
      message: fallbackMessage || t('applicationFormPage.windowOpenRange', {
        open: formatDate(selectedProgram.value.application_open_date),
        close: formatDate(selectedProgram.value.application_deadline),
      }),
    }
  }

  if (deadline) {
    return {
      canApply: true,
      reason: 'open',
      message: fallbackMessage || t('applicationFormPage.windowOpenUntil', {
        date: formatDate(selectedProgram.value.application_deadline),
      }),
    }
  }

  if (openDate) {
    return {
      canApply: true,
      reason: 'open',
      message: fallbackMessage || t('applicationFormPage.windowOpenedOn', {
        date: formatDate(selectedProgram.value.application_open_date),
      }),
    }
  }

  if (fallbackOpen === false) {
    return {
      canApply: false,
      reason: 'closed',
      message: fallbackMessage || t('applicationFormPage.windowNotOpen'),
    }
  }

  return {
    canApply: true,
    reason: 'open',
    message: fallbackMessage || t('applicationFormPage.windowOpenNow'),
  }
})

const createBlockedByWindow = computed(() => (
  !isEditMode.value && Boolean(applicationWindowState.value && !applicationWindowState.value.canApply)
))

watch(
  () => ({
    pid: form.value.program,
    edit: isEditMode.value,
    appId: route.params.id,
  }),
  ({ pid, edit, appId }) => {
    eligibilityPreviewPayload.value = null
    const next = { ...errors.value }
    delete next.program
    delete next.non_field_errors
    errors.value = next

    if (eligibilityCheckTimer) clearTimeout(eligibilityCheckTimer)
    if (!pid) return
    if (edit && !appId) return

    const seq = ++eligibilityCheckSeq
    eligibilityCheckTimer = setTimeout(async () => {
      eligibilityCheckTimer = null
      try {
        const prog = programs.value.find(p => String(p.id) === String(pid))
        const params = new URLSearchParams()
        if (edit && appId) params.set('application', String(appId))
        if (prog?.eligibility_ruleset) params.set('use_ruleset', 'true')
        const qs = params.toString()
        const url = `/api/programs/${pid}/check_eligibility/${qs ? `?${qs}` : ''}`
        const { data } = await api.get(url)
        if (seq !== eligibilityCheckSeq) return
        eligibilityPreviewPayload.value = data.eligible === false ? data : null
      } catch {
        if (seq !== eligibilityCheckSeq) return
        eligibilityPreviewPayload.value = null
      }
    }, 250)
  },
)

const dynamicFields = computed(() => (
  Object.entries(dynamicForm.value.schema?.properties || {}).map(([name, config]) => ({
    name,
    config,
    label: config.title || name,
    description: config.description || '',
    required: dynamicForm.value.required_fields.includes(name),
  }))
))

const hasDynamicFields = computed(() => dynamicFields.value.length > 0)

const isMultiStep = computed(() => (
  Boolean(dynamicForm.value.multi_step && dynamicForm.value.steps?.length)
))

const dynamicFormVisibilityContext = computed(() => {
  const p = form.value.program
  const n = p === '' || p == null ? NaN : Number(p)
  const viewerRoles = new Set()
  const role = authUser.value?.role
  if (role) viewerRoles.add(String(role))
  if (isAdmin.value) viewerRoles.add('admin')
  if (isCoordinator.value) viewerRoles.add('coordinator')
  return {
    program_id: Number.isFinite(n) ? n : null,
    has_assigned_coordinator: Boolean(applicationVisibilityContext.value.has_assigned_coordinator),
    viewer_roles: [...viewerRoles],
  }
})

const visibleFormSteps = computed(() => {
  const steps = dynamicForm.value.steps || []
  if (!isMultiStep.value) return steps
  const ctx = dynamicFormVisibilityContext.value
  return steps.filter(s => stepMeetsVisibleWhen(s, dynamicFormValues.value, ctx))
})

const stepScopedDynamicFields = computed(() => {
  if (!dynamicFields.value.length) return []
  if (!isMultiStep.value) return dynamicFields.value
  const step = visibleFormSteps.value[currentStepIndex.value]
  if (!step?.field_names?.length) return dynamicFields.value
  const allow = new Set(step.field_names)
  return dynamicFields.value.filter(f => allow.has(f.name))
})

const currentStepKey = computed(() => {
  if (!isMultiStep.value) return null
  const step = visibleFormSteps.value[currentStepIndex.value]
  return step?.key ?? null
})

const currentStepTitle = computed(() => {
  if (!isMultiStep.value) return ''
  const step = visibleFormSteps.value[currentStepIndex.value]
  return step?.title || ''
})

const isLastStep = computed(() => {
  if (!isMultiStep.value) return true
  return currentStepIndex.value >= visibleFormSteps.value.length - 1
})

const visibleDynamicFields = computed(() => {
  const ctx = dynamicFormVisibilityContext.value
  return stepScopedDynamicFields.value.filter((f) =>
    fieldMeetsVisibleWhen(f.config, dynamicFormValues.value, ctx))
})

const allVisibleDynamicFields = computed(() => {
  const ctx = dynamicFormVisibilityContext.value
  return dynamicFields.value.filter((f) =>
    fieldMeetsVisibleWhen(f.config, dynamicFormValues.value, ctx))
})

const currentStepDocumentTypesDisplay = computed(() => {
  const step = isMultiStep.value ? visibleFormSteps.value[currentStepIndex.value] : null
  const types = step?.required_document_types || []
  const layout = applicationDynamicLayout.value
  const docBlock =
    layout?.current_step === currentStepKey.value ? layout?.current_step_documents : null
  const items = docBlock?.items || []
  const byId = Object.fromEntries(items.map((i) => [i.document_type_id, i.status]))
  return types.map((t) => ({
    ...t,
    status: byId[t.id] || null,
  }))
})

const hasCurrentStepDocumentRequirements = computed(() => (
  currentStepDocumentTypesDisplay.value.length > 0
))

function documentStepStatusClass(status) {
  if (status === 'approved') return 'text-success text-capitalize small'
  if (status === 'pending_review') return 'text-warning small'
  if (status === 'resubmit_requested') return 'text-danger small'
  if (status === 'invalid') return 'text-danger small'
  if (status === 'missing') return 'text-muted small'
  return 'text-muted small'
}

function documentStepStatusLabel(status) {
  if (!status) return t('applicationFormPage.documentStep.notUploaded')
  const key = `applicationFormPage.documentStep.${status}`
  if (te(key)) return t(key)
  return String(status).replace(/_/g, ' ')
}

async function downloadStepTemplate(row) {
  if (row?.status === 'approved') return
  const typeId = row?.id
  const appId = route.params.id
  if (!typeId || !appId) return
  try {
    const response = await api.get(
      `/api/document-types/${typeId}/download-template/?application=${encodeURIComponent(appId)}`,
      { responseType: 'blob' },
    )
    const blob = new Blob([response.data], { type: 'application/octet-stream' })
    const objectUrl = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = objectUrl
    a.download = filenameFromContentDisposition(
      response.headers?.['content-disposition'],
      `${row.name || 'template'}.docx`,
    )
    a.rel = 'noopener noreferrer'
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(objectUrl)
  } catch (err) {
    console.error('Template download failed:', err)
    errorToast(t('applicationDetailPage.downloadTemplateError'))
  }
}

function normalizeProgramMatch(value) {
  return String(value || '')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

function startOfToday() {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return today
}

function parseDateOnly(dateString) {
  return parseLocalDate(dateString)
}

function applyProgramContext() {
  if (isEditMode.value || !route.query.program || !programs.value.length) return

  const requestedProgram = String(route.query.program)
  const matchedProgram = programs.value.find((program) => (
    String(program.id) === requestedProgram ||
    normalizeProgramMatch(program.name) === normalizeProgramMatch(requestedProgram)
  ))

  if (matchedProgram) {
    form.value.program = matchedProgram.id
  }
}

function buildProgramQueryParams() {
  const base = { is_active: true, ordering: 'name', eligible_for_me: true }
  if (isEditMode.value) return { is_active: true, ordering: 'name' }
  const p = { ...base }
  const f = programFilters.value
  if (f.ordering) p.ordering = f.ordering
  const q = (f.search || '').trim()
  if (q) p.search = q
  const lang = (f.required_language || '').trim()
  if (lang) p.required_language = lang
  if (f.min_language_level) p.min_language_level = f.min_language_level
  if (f.start_date_after) p.start_date_after = f.start_date_after
  if (f.start_date_before) p.start_date_before = f.start_date_before
  if (f.min_gpa_max !== '' && f.min_gpa_max != null) {
    const n = Number(f.min_gpa_max)
    if (!Number.isNaN(n)) p.min_gpa_max = n
  }
  if (f.accepting_applications) p.accepting_applications = true
  return p
}

function clearProgramFilters() {
  if (programFilterDebounce != null) {
    clearTimeout(programFilterDebounce)
    programFilterDebounce = null
  }
  suppressProgramFilterWatch = true
  programFilters.value = deserializeApplicationProgramFilters({})
  fetchPrograms().finally(() => {
    suppressProgramFilterWatch = false
  })
}

function saveProgramFilterPreset() {
  savePresetToApi(() => serializeApplicationProgramFilters(programFilters.value))
}

function applyProgramFilterPreset(p) {
  if (programFilterDebounce != null) {
    clearTimeout(programFilterDebounce)
    programFilterDebounce = null
  }
  suppressProgramFilterWatch = true
  programFilters.value = deserializeApplicationProgramFilters(p.filters)
  fetchPrograms().finally(() => {
    suppressProgramFilterWatch = false
  })
}

async function fetchPrograms() {
  if (!isEditMode.value) programsLoading.value = true
  try {
    loadingMessage.value = t('applicationFormPage.loadingPrograms')
    const response = await api.get('/api/programs/', {
      params: buildProgramQueryParams(),
    })
    const list = response.data.results || response.data
    programs.value = Array.isArray(list) ? list : []
    if (
      form.value.program
      && !programs.value.some((pr) => String(pr.id) === String(form.value.program))
    ) {
      form.value.program = ''
    }
  } catch (err) {
    console.error('Failed to fetch programs:', err)
    errorToast(t('applicationFormPage.toastLoadPrograms'))
  } finally {
    programsLoading.value = false
  }
}

function resetDynamicForm() {
  dynamicForm.value = {
    id: null,
    name: '',
    description: '',
    schema: {},
    ui_schema: {},
    required_fields: [],
    multi_step: false,
    steps: [],
  }
  dynamicFormValues.value = {}
  dynamicFieldErrors.value = {}
  dynamicFormErrors.value = []
  dynamicFormLoadError.value = ''
  currentStepIndex.value = 0
}

function syncStepFromApplicationLayout() {
  const layout = applicationDynamicLayout.value
  if (!layout?.multi_step || !visibleFormSteps.value.length) {
    currentStepIndex.value = 0
    return
  }
  const idx = visibleFormSteps.value.findIndex((s) => s.key === layout.current_step)
  currentStepIndex.value = idx >= 0 ? idx : 0
}

watch(
  visibleFormSteps,
  (steps) => {
    if (!steps.length) {
      currentStepIndex.value = 0
      return
    }
    if (currentStepIndex.value >= steps.length) {
      currentStepIndex.value = steps.length - 1
    }
  },
  { deep: true },
)

function goToPreviousStep() {
  if (currentStepIndex.value > 0) {
    currentStepIndex.value -= 1
  }
}

function normalizeInitialFieldValue(field, value) {
  if (value === undefined || value === null) {
    if (field.type === 'array') return []
    if (field.type === 'boolean') return false
    return ''
  }

  if (field.type === 'array') {
    return Array.isArray(value) ? value : [value]
  }

  if (field.type === 'boolean') {
    return Boolean(value)
  }

  if (field.type === 'number' || field.type === 'integer') {
    return typeof value === 'number' ? value : Number(value)
  }

  return value
}

function initializeDynamicFormValues(schema, responses = {}) {
  const nextValues = {}
  const properties = schema?.properties || {}

  for (const [name, config] of Object.entries(properties)) {
    nextValues[name] = normalizeInitialFieldValue(config, responses[name])
  }

  dynamicFormValues.value = nextValues
  dynamicFieldErrors.value = {}
}

let dynamicFormLoadSeq = 0

async function loadDynamicForm(formTypeId, responses = null) {
  const seq = ++dynamicFormLoadSeq
  if (!formTypeId) {
    resetDynamicForm()
    return
  }

  dynamicFormLoading.value = true
  dynamicFormLoadError.value = ''
  dynamicFormErrors.value = []

  try {
    const params = {}
    const expectedProgram = form.value.program
    if (expectedProgram) {
      params.program = expectedProgram
    }
    const response = await api.get(
      `/api/application-forms/form-types/${formTypeId}/form_schema/`,
      { params },
    )
    if (seq !== dynamicFormLoadSeq) return
    if (String(form.value.program || '') !== String(expectedProgram || '')) return
    dynamicForm.value = {
      ...response.data,
      multi_step: Boolean(response.data.multi_step),
      steps: Array.isArray(response.data.steps) ? response.data.steps : [],
    }
    initializeDynamicFormValues(response.data.schema, responses || {})
    syncStepFromApplicationLayout()
  } catch (err) {
    if (seq !== dynamicFormLoadSeq) return
    console.error('Failed to load dynamic form schema:', err)
    resetDynamicForm()
    dynamicFormLoadError.value = t('applicationFormPage.dynamicFormLoadFailed')
  } finally {
    if (seq === dynamicFormLoadSeq) {
      dynamicFormLoading.value = false
    }
  }
}

function applyApplicationVisibilityFromResponse(data) {
  if (!data || typeof data !== 'object') return
  if (!('assigned_coordinator' in data)) return
  applicationVisibilityContext.value = {
    ...applicationVisibilityContext.value,
    has_assigned_coordinator: Boolean(data.assigned_coordinator),
  }
}

async function fetchApplication() {
  if (!isEditMode.value) return

  try {
    loadingMessage.value = t('applicationFormPage.loadingApplication')
    const response = await api.get(`/api/applications/${route.params.id}/`)

    suppressHostCascadeReset = true
    const institutionText = response.data.host_institution_text || ''
    const schoolText = response.data.host_school_text || response.data.host_school_name || ''
    const academicText = response.data.host_academic_program_text
      || response.data.host_academic_program_name || ''
    form.value = {
      program: response.data.program?.id || response.data.program,
      host_institution: response.data.host_institution
        || (institutionText ? HOST_DEST_NOT_LISTED : ''),
      host_school: response.data.host_school
        || (schoolText && !response.data.host_institution ? '' : (schoolText ? HOST_DEST_NOT_LISTED : '')),
      host_academic_program: response.data.host_academic_program
        || (academicText && !response.data.host_school ? '' : (academicText ? HOST_DEST_NOT_LISTED : '')),
      host_institution_text: institutionText,
      host_school_name: schoolText,
      host_school_text: schoolText,
      host_academic_program_name: academicText,
      host_academic_program_text: academicText,
    }
    // When only free-text school/program exists under a catalog institution, keep FK empty
    // and show free-text inputs.
    if (!response.data.host_school && schoolText) {
      form.value.host_school = HOST_DEST_NOT_LISTED
    }
    if (!response.data.host_academic_program && academicText) {
      form.value.host_academic_program = HOST_DEST_NOT_LISTED
    }
    applicationStatus.value = response.data.status || ''
    applyApplicationVisibilityFromResponse(response.data)
    pendingDynamicResponses.value = response.data.dynamic_form_submission?.responses || null
    applicationDynamicLayout.value = response.data.dynamic_form_layout || null

    if (form.value.program) {
      await fetchHostInstitutions(form.value.program)
    }
    if (form.value.host_institution) {
      await fetchHostSchools(form.value.host_institution)
    }
    if (form.value.host_school) {
      await fetchHostAcademicPrograms(form.value.host_school)
    }
    suppressHostCascadeReset = false
  } catch (err) {
    suppressHostCascadeReset = false
    console.error('Failed to fetch application:', err)
    errorToast(t('applicationFormPage.toastLoadApplication'))
    router.push({ name: 'Applications' })
  }
}

function isSelectField(field) {
  return field.config.type === 'string' && Array.isArray(field.config.enum)
}

function isArrayField(field) {
  return field.config.type === 'array' && Array.isArray(field.config.items?.enum)
}

function isBooleanField(field) {
  return field.config.type === 'boolean'
}

function isNumericField(field) {
  return field.config.type === 'number' || field.config.type === 'integer'
}

function isTextareaField(field) {
  return !isSelectField(field)
    && field.config.type === 'string'
    && (
      field.config.maxLength > 200
      || dynamicForm.value.ui_schema?.[field.name]?.['ui:widget'] === 'textarea'
    )
}

function getFieldOptions(field) {
  if (isSelectField(field)) return field.config.enum
  if (isArrayField(field)) return field.config.items.enum
  return []
}

function getFieldPlaceholder(field) {
  return dynamicForm.value.ui_schema?.[field.name]?.['ui:placeholder'] || ''
}

function getTextareaRows(field) {
  return dynamicForm.value.ui_schema?.[field.name]?.['ui:rows'] || 4
}

function getInputType(field) {
  if (isNumericField(field)) return 'number'

  switch (field.config.format) {
    case 'email':
      return 'email'
    case 'url':
      return 'url'
    case 'date':
      return 'date'
    case 'datetime':
      return 'datetime-local'
    default:
      return 'text'
  }
}

function hasValue(value, field) {
  if (field.config.type === 'boolean') return value === true || value === false
  if (field.config.type === 'array') return Array.isArray(value) && value.length > 0
  return value !== null && value !== undefined && String(value).trim() !== ''
}

function validateDynamicForm(fieldList) {
  const nextErrors = {}
  const list = fieldList || dynamicFields.value

  for (const field of list) {
    if (field.required && !hasValue(dynamicFormValues.value[field.name], field)) {
      nextErrors[field.name] = t('applicationFormPage.fieldRequired')
    }
  }

  dynamicFieldErrors.value = nextErrors
  return Object.keys(nextErrors).length === 0
}

function buildDynamicPayload(fieldList) {
  const payload = {}
  const list = fieldList || dynamicFields.value

  for (const field of list) {
    const value = dynamicFormValues.value[field.name]
    if (!hasValue(value, field)) continue
    payload[`df_${field.name}`] = value
  }

  return payload
}

async function scrollToFirstValidationAlert() {
  await nextTick()
  eligibilityAlertRef.value?.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' })
  if (!programIssueMessages.value.length) {
    otherFieldErrorsRef.value?.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' })
  }
}

function validateHostDestinationClient() {
  if (!hostDestinationConfigured.value) return true
  const required = hostDestinationRequired.value
  const hasInstitution = hostInstitutionUsesFreeText.value || hostInstitutionNotListed.value
    ? Boolean(String(form.value.host_institution_text || '').trim())
    : Boolean(form.value.host_institution && form.value.host_institution !== HOST_DEST_NOT_LISTED)
  // Optional + nothing started → skip client checks (server readiness still applies).
  if (!required && !hasInstitution && !form.value.host_school && !form.value.host_school_name
    && !form.value.host_academic_program && !form.value.host_academic_program_name
    && !form.value.host_institution_text) {
    return true
  }
  if (!required && !hasInstitution) return true

  const nextErrors = { ...errors.value }
  let ok = true
  if (required || hasInstitution) {
    if (!hasInstitution) {
      nextErrors.host_institution = [t('applicationFormPage.selectHostInstitution')]
      ok = false
    }
  }
  if (hasInstitution || required) {
    if (hostSchoolNeedsFreeText.value) {
      if (!String(form.value.host_school_name || form.value.host_school_text || '').trim()) {
        nextErrors.host_school_name = [t('applicationFormPage.hostSchoolFreeTextPlaceholder')]
        ok = false
      }
    } else if (!form.value.host_school || form.value.host_school === HOST_DEST_NOT_LISTED) {
      nextErrors.host_school = [t('applicationFormPage.selectHostSchool')]
      ok = false
    }
    if (hostAcademicProgramNeedsFreeText.value) {
      if (!String(
        form.value.host_academic_program_name || form.value.host_academic_program_text || '',
      ).trim()) {
        nextErrors.host_academic_program_name = [
          t('applicationFormPage.hostAcademicProgramFreeTextPlaceholder'),
        ]
        ok = false
      }
    } else if (
      !form.value.host_academic_program
      || form.value.host_academic_program === HOST_DEST_NOT_LISTED
    ) {
      nextErrors.host_academic_program = [t('applicationFormPage.selectHostAcademicProgram')]
      ok = false
    }
  }
  if (!ok) errors.value = nextErrors
  return ok
}

async function handleSubmit() {
  if (submitting.value) return
  errors.value = {}
  dynamicFormErrors.value = []
  // Lock early so overlapping clicks during profile/client validation cannot double-create.
  submitting.value = true

  try {
    if (!(await persistProfileEligibility())) {
      errorToast(t('applicationFormPage.toastFixErrors'))
      return
    }

    if (!validateHostDestinationClient()) {
      errorToast(t('applicationFormPage.toastFixErrors'))
      await scrollToFirstValidationAlert()
      return
    }

    if (hasDynamicFields.value) {
      if (isMultiStep.value && !isLastStep.value) {
        if (!validateDynamicForm(visibleDynamicFields.value)) {
          errorToast(t('applicationFormPage.toastFixErrors'))
          return
        }
      } else if (!validateDynamicForm(allVisibleDynamicFields.value)) {
        errorToast(t('applicationFormPage.toastFixErrors'))
        return
      }
    }

    const useMulti = isMultiStep.value
    const fieldsForPayload = useMulti ? visibleDynamicFields.value : allVisibleDynamicFields.value
    const data = {
      program: form.value.program,
      ...hostDestinationPayload(),
      ...buildDynamicPayload(fieldsForPayload),
    }
    if (useMulti && currentStepKey.value) {
      data.dynamic_form_current_step = currentStepKey.value
    }

    let response
    if (isEditMode.value) {
      response = await api.patch(`/api/applications/${route.params.id}/`, data)
    } else {
      response = await api.post('/api/applications/', data)
    }

    applyApplicationVisibilityFromResponse(response.data)

    let okMessage = isEditMode.value
      ? t('applicationFormPage.toastUpdated')
      : t('applicationFormPage.toastCreated')

    if (useMulti && !isLastStep.value) {
      if (!isEditMode.value) {
        await router.replace({ name: 'ApplicationEdit', params: { id: response.data.id } })
      }
      applicationDynamicLayout.value = response.data.dynamic_form_layout || applicationDynamicLayout.value
      syncStepFromApplicationLayout()
      dynamicFieldErrors.value = {}
      const sentStep = data.dynamic_form_current_step
      const newCur = response.data.dynamic_form_layout?.current_step
      if (sentStep && newCur && sentStep === newCur) {
        okMessage += t('applicationFormPage.multiStepDocumentsHint')
      }
      success(okMessage)
    } else {
      success(okMessage)
      router.push({ name: 'ApplicationDetail', params: { id: response.data.id } })
    }
  } catch (err) {
    console.error('Failed to save application:', err)
    const data = err.response?.data
    if (!isEditMode.value && isIncompleteProfileError(data)) {
      errorToast(t('applicationFormPage.profileRequiredToast'))
      await router.replace({ name: 'Profile', query: { next: route.fullPath } })
      return
    }
    if (applyServerValidationErrors(data, errors, dynamicFormErrors)) {
      errorToast(t('applicationFormPage.toastFixErrors'))
      await scrollToFirstValidationAlert()
    } else {
      errorToast(t('applicationFormPage.toastSaveFailed'))
    }
  } finally {
    submitting.value = false
  }
}

async function saveDraft() {
  if (submitting.value) return
  errors.value = {}
  dynamicFormErrors.value = []
  submitting.value = true

  try {
    if (!(await persistProfileEligibility())) {
      errorToast(t('applicationFormPage.toastFixErrors'))
      return
    }

    if (hasDynamicFields.value && isMultiStep.value) {
      if (!validateDynamicForm(visibleDynamicFields.value)) {
        errorToast(t('applicationFormPage.toastFixErrors'))
        return
      }
    } else if (hasDynamicFields.value && !validateDynamicForm(allVisibleDynamicFields.value)) {
      errorToast(t('applicationFormPage.toastFixErrors'))
      return
    }

    const useMulti = isMultiStep.value
    const fieldsForPayload = useMulti ? visibleDynamicFields.value : allVisibleDynamicFields.value
    const data = {
      program: form.value.program,
      ...hostDestinationPayload(),
      ...buildDynamicPayload(fieldsForPayload),
    }
    if (useMulti && currentStepKey.value) {
      data.dynamic_form_current_step = currentStepKey.value
    }

    let response
    if (isEditMode.value) {
      response = await api.patch(`/api/applications/${route.params.id}/`, data)
    } else {
      response = await api.post('/api/applications/', data)
    }
    applyApplicationVisibilityFromResponse(response.data)
    success(t('applicationFormPage.toastDraftSaved'))
    applicationDynamicLayout.value = response.data.dynamic_form_layout || applicationDynamicLayout.value
    if (useMulti) {
      syncStepFromApplicationLayout()
      if (!isEditMode.value && response.data?.id) {
        await router.replace({ name: 'ApplicationEdit', params: { id: response.data.id } })
      }
    } else {
      router.push({ name: 'ApplicationDetail', params: { id: response.data.id } })
    }
  } catch (err) {
    console.error('Failed to save draft:', err)
    const data = err.response?.data
    if (!isEditMode.value && isIncompleteProfileError(data)) {
      errorToast(t('applicationFormPage.profileRequiredToast'))
      await router.replace({ name: 'Profile', query: { next: route.fullPath } })
      return
    }
    if (applyServerValidationErrors(data, errors, dynamicFormErrors)) {
      errorToast(t('applicationFormPage.toastFixErrors'))
      await scrollToFirstValidationAlert()
    } else {
      errorToast(t('applicationFormPage.toastDraftSaveFailed'))
    }
  } finally {
    submitting.value = false
  }
}

function formatDate(dateString) {
  return formatCalendarDate({
    dateString,
    locale: locale.value,
    fallback: t('applicationFormPage.notAvailable'),
    month: 'long',
  })
}

function calculateDuration(startDate, endDate) {
  if (!startDate || !endDate) return t('applicationFormPage.notAvailable')

  const start = parseDateOnly(startDate)
  const end = parseDateOnly(endDate)
  if (!start || !end) return t('applicationFormPage.notAvailable')
  const days = Math.ceil((end - start) / (1000 * 60 * 60 * 24))
  const months = Math.round(days / 30)

  if (months < 2) return t('applicationFormPage.durationDays', { n: days })
  return t('applicationFormPage.durationMonths', { n: months })
}

onMounted(async () => {
  loading.value = true

  if (!isEditMode.value && !(await loadProfileGate())) {
    loading.value = false
    return
  }

  if (!isEditMode.value) {
    await loadPresets()
    const defaultPreset = savedPresets.value.find((preset) => preset.is_default)
    if (defaultPreset) {
      programFilters.value = deserializeApplicationProgramFilters(defaultPreset.filters)
    }
  }

  await fetchPrograms()
  applyProgramContext()

  if (isEditMode.value) {
    await fetchApplication()
  }

  loading.value = false
})

watch(
  programFilters,
  () => {
    if (suppressProgramFilterWatch || isEditMode.value) return
    if (programFilterDebounce != null) clearTimeout(programFilterDebounce)
    programFilterDebounce = setTimeout(() => {
      programFilterDebounce = null
      fetchPrograms()
    }, 400)
  },
  { deep: true },
)

watch(isEditMode, (edit) => {
  if (!edit) {
    applicationVisibilityContext.value = { has_assigned_coordinator: false }
  }
})

watch(
  () => ({
    formTypeId: selectedProgram.value?.application_form || null,
    programId: form.value.program || null,
  }),
  async (curr, prev) => {
    const formTypeId = curr.formTypeId
    if (!formTypeId) {
      resetDynamicForm()
      pendingDynamicResponses.value = null
      applicationDynamicLayout.value = null
      return
    }

    const prevForm = prev?.formTypeId
    const prevProgram = prev?.programId
    if (prevForm !== formTypeId || prevProgram !== curr.programId) {
      currentStepIndex.value = 0
    }

    const responses = prevForm === formTypeId && prevProgram === curr.programId
      ? dynamicFormValues.value
      : (pendingDynamicResponses.value || {})

    await loadDynamicForm(formTypeId, responses)
    pendingDynamicResponses.value = null
  }
)

watch(
  () => form.value.program,
  async (programId, prev) => {
    if (suppressHostCascadeReset) return
    if (String(programId || '') === String(prev || '')) return
    form.value.host_institution = ''
    form.value.host_school = ''
    form.value.host_academic_program = ''
    form.value.host_institution_text = ''
    form.value.host_school_name = ''
    form.value.host_school_text = ''
    form.value.host_academic_program_name = ''
    form.value.host_academic_program_text = ''
    applyProgramGradeScalePolicy()
    await fetchHostInstitutions(programId)
  },
)

watch(
  () => form.value.host_institution,
  async (institutionId, prev) => {
    if (suppressHostCascadeReset) return
    if (String(institutionId || '') === String(prev || '')) return
    form.value.host_school = ''
    form.value.host_academic_program = ''
    form.value.host_school_name = ''
    form.value.host_school_text = ''
    form.value.host_academic_program_name = ''
    form.value.host_academic_program_text = ''
    if (institutionId !== HOST_DEST_NOT_LISTED) {
      form.value.host_institution_text = ''
    }
    await fetchHostSchools(institutionId)
  },
)

watch(
  () => form.value.host_school,
  async (schoolId, prev) => {
    if (suppressHostCascadeReset) return
    if (String(schoolId || '') === String(prev || '')) return
    form.value.host_academic_program = ''
    form.value.host_academic_program_name = ''
    form.value.host_academic_program_text = ''
    if (schoolId !== HOST_DEST_NOT_LISTED) {
      form.value.host_school_name = ''
      form.value.host_school_text = ''
    }
    await fetchHostAcademicPrograms(schoolId)
  },
)
</script>

<style scoped>
.application-form-page {
  background-color: var(--seim-app-bg);
}

.form-label {
  font-weight: 500;
}

.alert-info {
  background-color: var(--info-light, rgba(13, 202, 240, 0.12));
  border-color: rgba(13, 202, 240, 0.35);
  color: var(--seim-surface-text);
}

.card {
  border: none;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
}

.alert-heading {
  font-size: 0.95rem;
  font-weight: 600;
}

.alert ul {
  font-size: 0.9rem;
}
</style>
