<template>
  <div class="admin-dynform-editor">
    <PageHeader :title="formName || t('adminDynforms.builderTitle')" :subtitle="t('adminDynforms.builderSubtitle')">
      <template #breadcrumb>
        <PageBreadcrumb
          :aria-label="t('adminCommon.breadcrumbAria')"
          :items="[
            { to: { name: 'AdminDynforms' }, label: t('route.names.AdminDynforms') },
            { label: t('route.names.AdminDynformEditor') },
          ]"
        />
      </template>
      <template #actions>
        <button type="button" class="btn btn-outline-secondary" data-testid="dynforms-preview-toggle" @click="showPreview = !showPreview">
          {{ showPreview ? t('adminDynforms.hidePreview') : t('adminDynforms.showPreview') }}
        </button>
        <button
          type="button"
          class="btn btn-primary d-none d-lg-inline-flex"
          :disabled="saving"
          data-testid="dynforms-save"
          @click="save"
        >
          {{ t('adminCommon.save') }}
        </button>
      </template>
    </PageHeader>

    <PageStateShell
      :loading="loading"
      :error="error || ''"
      skeleton="none"
      :loading-label="t('adminCommon.loading')"
    >
    <div class="row g-3">
      <div class="col-lg-3">
        <div class="card">
          <div class="card-header">{{ t('adminDynforms.palette') }}</div>
          <div class="list-group list-group-flush">
            <button
              v-for="fieldType in fieldTypes"
              :key="fieldType.type"
              type="button"
              class="list-group-item list-group-item-action"
              :data-testid="`dynforms-add-${fieldType.type}`"
              @click="addField(fieldType.type)"
            >
              <i :class="`bi ${fieldType.icon} me-2`" aria-hidden="true"></i>
              <span class="fw-medium">{{ fieldType.name }}</span>
              <div class="small text-muted">{{ fieldType.desc }}</div>
            </button>
          </div>
        </div>
      </div>

      <div class="col-lg-5">
        <div class="card mb-3">
          <div class="card-body">
            <label class="form-label">{{ t('adminForms.fields.name') }}</label>
            <input v-model="formName" class="form-control mb-3" type="text" data-testid="dynforms-form-name" />
            <label class="form-label">{{ t('adminForms.fields.description') }}</label>
            <textarea v-model="formDescription" class="form-control" rows="2" />
          </div>
        </div>
        <div class="card">
          <div class="card-header">{{ t('adminDynforms.canvas') }}</div>
          <div class="list-group list-group-flush" data-testid="dynforms-canvas">
            <div v-if="!fields.length" class="list-group-item text-muted">{{ t('adminDynforms.emptyCanvas') }}</div>
            <div
              v-for="(field, index) in fields"
              :key="field.id"
              class="list-group-item list-group-item-action"
              :class="{ active: selectedId === field.id }"
              role="button"
              tabindex="0"
              :aria-pressed="selectedId === field.id ? 'true' : 'false'"
              :data-testid="`dynforms-canvas-field-${field.id}`"
              @mousedown="onCanvasRowMouseDown"
              @click="selectField(field.id)"
              @keydown.enter.prevent="selectField(field.id)"
              @keydown.space.prevent="selectField(field.id)"
            >
              <div class="d-flex justify-content-between align-items-start gap-2">
                <div>
                  <div class="fw-medium">{{ field.label }}</div>
                  <div class="small">{{ field.type }}{{ field.required ? ` · ${t('adminDynforms.required')}` : '' }}</div>
                </div>
                <div class="btn-group btn-group-sm dynforms-field-actions" role="group">
                  <button
                    type="button"
                    class="btn btn-outline-secondary seim-tap-target dynforms-field-action"
                    :disabled="index === 0"
                    :aria-label="t('adminDynforms.moveFieldUp')"
                    data-testid="dynforms-move-up"
                    @click.stop="moveField(index, -1)"
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    class="btn btn-outline-secondary seim-tap-target dynforms-field-action"
                    :disabled="index === fields.length - 1"
                    :aria-label="t('adminDynforms.moveFieldDown')"
                    data-testid="dynforms-move-down"
                    @click.stop="moveField(index, 1)"
                  >
                    ↓
                  </button>
                  <button
                    type="button"
                    class="btn btn-outline-danger seim-tap-target dynforms-field-action"
                    :aria-label="t('adminDynforms.removeField')"
                    data-testid="dynforms-remove-field"
                    @click.stop="removeField(index)"
                  >
                    ×
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="col-lg-4">
        <div v-if="selected" :key="selected.id" class="card mb-3" data-testid="dynforms-field-settings">
          <div class="card-header">{{ t('adminDynforms.fieldSettings') }}</div>
          <div class="card-body">
            <label class="form-label" :for="`dynforms-field-label-${selected.id}`">{{ t('adminDynforms.fieldLabel') }}</label>
            <input
              :id="`dynforms-field-label-${selected.id}`"
              ref="labelInput"
              v-model="selected.label"
              class="form-control mb-3"
              type="text"
              data-testid="dynforms-field-label"
            />
            <div class="form-check mb-3">
              <input id="fieldRequired" v-model="selected.required" class="form-check-input" type="checkbox" />
              <label class="form-check-label" for="fieldRequired">{{ t('adminDynforms.required') }}</label>
            </div>
            <label class="form-label">{{ t('adminDynforms.placeholder') }}</label>
            <input v-model="selected.placeholder" class="form-control mb-3" type="text" />
            <label class="form-label">{{ t('adminDynforms.helpText') }}</label>
            <input v-model="selected.helpText" class="form-control mb-3" type="text" />
            <div v-if="selected.type === 'select' || selected.type === 'radio'">
              <label class="form-label">{{ t('adminDynforms.options') }}</label>
              <textarea
                class="form-control"
                rows="4"
                :value="optionsText"
                data-testid="dynforms-field-options"
                @input="setOptions($event.target.value)"
              />
              <div class="form-text">{{ t('adminDynforms.optionsHelp') }}</div>
            </div>
          </div>
        </div>

        <div v-if="showPreview" class="card" data-testid="dynforms-preview">
          <div class="card-header">{{ t('adminDynforms.preview') }}</div>
          <div class="card-body">
            <div v-if="!fields.length" class="text-muted">{{ t('adminDynforms.emptyCanvas') }}</div>
            <div v-for="field in fields" :key="`preview-${field.id}`" class="mb-3">
              <label class="form-label">
                {{ field.label }}
                <span v-if="field.required" class="text-danger">*</span>
              </label>
              <textarea v-if="field.type === 'textarea'" class="form-control" rows="3" :placeholder="field.placeholder" disabled />
              <select v-else-if="field.type === 'select'" class="form-select" disabled>
                <option v-for="opt in field.options" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
              </select>
              <div v-else-if="field.type === 'radio'">
                <div v-for="opt in field.options" :key="opt.value" class="form-check">
                  <input class="form-check-input" type="radio" disabled />
                  <label class="form-check-label">{{ opt.label }}</label>
                </div>
              </div>
              <div v-else-if="field.type === 'checkbox'" class="form-check">
                <input class="form-check-input" type="checkbox" disabled />
                <label class="form-check-label">{{ field.label }}</label>
              </div>
              <input v-else class="form-control" :type="field.type === 'file' ? 'file' : field.type" :placeholder="field.placeholder" disabled />
              <div v-if="field.helpText" class="form-text">{{ field.helpText }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
    </PageStateShell>

    <div class="admin-dynform-editor__sticky-save d-lg-none" data-testid="dynforms-sticky-save">
      <button
        type="button"
        class="btn btn-primary w-100 seim-tap-target"
        :disabled="saving"
        data-testid="dynforms-save-mobile"
        @click="save"
      >
        <span v-if="saving" class="spinner-border spinner-border-sm me-1" aria-hidden="true" />
        {{ t('adminCommon.save') }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import PageHeader from '@/components/PageHeader.vue'
import PageBreadcrumb from '@/components/PageBreadcrumb.vue'
import PageStateShell from '@/components/State/PageStateShell.vue'
import api from '@/services/api'
import { useToast } from '@/composables/useToast'
import { FIELD_TYPES, createField, fieldsFromSchema, schemaFromFields } from '@/utils/formBuilderSchema'

const { t } = useI18n()
const route = useRoute()
const { success, error: errorToast } = useToast()

const fieldTypes = FIELD_TYPES
const loading = ref(true)
const saving = ref(false)
const error = ref(null)
const formName = ref('')
const formDescription = ref('')
const formType = ref('application')
const isActive = ref(true)
const stepDefinitions = ref([])
const fields = ref([])
const selectedId = ref(null)
const showPreview = ref(true)
const labelInput = ref(null)

const selected = computed(() => fields.value.find((field) => field.id === selectedId.value) || null)
const optionsText = computed(() =>
  (selected.value?.options || []).map((opt) => `${opt.label}|${opt.value}`).join('\n'),
)

let labelFocusSeq = 0

function onCanvasRowMouseDown(event) {
  if (event.target.closest('button')) return
  event.preventDefault()
}

async function selectField(id) {
  const seq = ++labelFocusSeq
  selectedId.value = id
  await nextTick()
  if (seq !== labelFocusSeq) return
  const el = labelInput.value
  if (!el || typeof el.focus !== 'function') return
  el.focus({ preventScroll: true })
  if (typeof el.select === 'function') el.select()
}

function addField(type) {
  const field = createField(type)
  fields.value.push(field)
  selectField(field.id)
}

function removeField(index) {
  const [removed] = fields.value.splice(index, 1)
  if (selectedId.value === removed?.id) {
    const nextId = fields.value[0]?.id || null
    if (nextId) selectField(nextId)
    else selectedId.value = null
  }
}

function moveField(index, delta) {
  const next = index + delta
  if (next < 0 || next >= fields.value.length) return
  const copy = [...fields.value]
  const [item] = copy.splice(index, 1)
  copy.splice(next, 0, item)
  fields.value = copy
}

function setOptions(text) {
  if (!selected.value) return
  selected.value.options = text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [label, value] = line.split('|')
      return { label: (label || value || '').trim(), value: (value || label || '').trim() }
    })
}

async function load() {
  loading.value = true
  error.value = null
  try {
    const response = await api.get(`/api/application-forms/form-types/${route.params.id}/`)
    const ft = response.data || {}
    formName.value = ft.name || ''
    formDescription.value = ft.description || ''
    formType.value = ft.form_type || 'application'
    isActive.value = Boolean(ft.is_active)
    stepDefinitions.value = ft.step_definitions || []
    fields.value = fieldsFromSchema(ft.schema || {}, ft.ui_schema || {})
    selectedId.value = fields.value[0]?.id || null
  } catch {
    error.value = t('adminDynforms.loadDetailError')
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  try {
    const { schema, uiSchema } = schemaFromFields(fields.value)
    await api.patch(`/api/application-forms/form-types/${route.params.id}/`, {
      name: formName.value,
      description: formDescription.value,
      form_type: formType.value,
      is_active: isActive.value,
      schema,
      ui_schema: uiSchema,
      step_definitions: stepDefinitions.value,
    })
    success(t('adminDynforms.toastSaved'))
  } catch {
    errorToast(t('adminDynforms.saveError'))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.admin-dynform-editor {
  padding-bottom: 0;
}

@media (max-width: 991.98px) {
  .admin-dynform-editor {
    /* Reserve space so the sticky save bar never covers canvas fields. */
    padding-bottom: 5rem;
  }
}

.dynforms-field-actions {
  flex-wrap: nowrap;
}

.dynforms-field-action {
  min-width: 2.75rem;
  min-height: 2.75rem;
}

.admin-dynform-editor__sticky-save {
  position: fixed;
  z-index: 1020;
  left: 0;
  right: 0;
  bottom: 0;
  padding: 0.75rem 1rem calc(0.75rem + env(safe-area-inset-bottom, 0px));
  background: var(--seim-surface-bg, #fff);
  border-top: 1px solid var(--seim-border-color, #dee2e6);
  box-shadow: 0 -0.25rem 0.75rem rgba(0, 0, 0, 0.06);
}
</style>
