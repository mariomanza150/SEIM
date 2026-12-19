<template>
  <div class="program-compare-page" data-testid="program-compare-page">
    <PageHeader
      :title="t('route.names.ProgramCompare')"
      :subtitle="t('programComparePage.pageSubtitle')"
      icon-class="bi bi-columns-gap"
    >
      <template #breadcrumb>
        <PageBreadcrumb
          :aria-label="t('programComparePage.breadcrumbAria')"
          :items="[
            { to: { name: 'Dashboard' }, label: t('route.names.Dashboard') },
            { label: t('route.names.ProgramCompare') },
          ]"
        />
      </template>
      <template #actions>
        <router-link :to="{ name: 'ApplicationNew' }" class="btn btn-primary">
          <i class="bi bi-plus-circle me-1"></i>{{ t('programComparePage.newApplication') }}
        </router-link>
      </template>
    </PageHeader>

    <PageStateShell
      :loading="loading"
      :error="loadError"
      :empty="showEmptyCatalog"
      :empty-title="t('programComparePage.emptyPrograms')"
      skeleton="table"
      :loading-label="t('programComparePage.loadingPrograms')"
    >
        <div class="card mb-4">
          <div class="card-body">
            <label class="form-label fw-semibold" for="program-compare-search">{{
              t('programComparePage.pickerLabel', { current: selectedIds.length, max: maxCompare })
            }}</label>
            <input
              id="program-compare-search"
              v-model="searchQuery"
              type="search"
              class="form-control mb-3"
              data-testid="program-compare-search"
              :placeholder="t('programComparePage.searchPlaceholder')"
              autocomplete="off"
              @input="onSearchInput"
            >
            <div class="row g-2 program-picker-scroll" data-testid="program-compare-picker">
              <div
                v-for="p in pickerPrograms"
                :key="p.id"
                class="col-md-6 col-xl-4"
              >
                <div class="form-check">
                  <input
                    :id="`cmp-${p.id}`"
                    class="form-check-input"
                    type="checkbox"
                    :checked="selectedIds.includes(p.id)"
                    :disabled="!selectedIds.includes(p.id) && selectedIds.length >= maxCompare"
                    @change="toggleId(p.id, $event.target.checked)"
                  >
                  <label class="form-check-label" :for="`cmp-${p.id}`">{{ p.name }}</label>
                </div>
              </div>
            </div>
            <p
              v-if="!optionsLoading && !pickerPrograms.length"
              class="small text-muted mb-0 mt-2"
              data-testid="program-compare-no-results"
            >
              {{ t('programComparePage.noSearchResults') }}
            </p>
            <div class="mt-3 d-flex flex-wrap gap-2 align-items-center">
              <button type="button" class="btn btn-outline-secondary btn-sm" @click="clearSelection">
                {{ t('programComparePage.clearSelection') }}
              </button>
              <button
                v-if="hasMoreOptions"
                type="button"
                class="btn btn-outline-primary btn-sm"
                data-testid="program-compare-load-more"
                :disabled="optionsLoading"
                @click="loadMoreOptions"
              >
                {{ optionsLoading ? t('programComparePage.loadingMore') : t('programComparePage.loadMore') }}
              </button>
              <span
                v-else-if="optionsLoading"
                class="small text-muted"
                data-testid="program-compare-options-loading"
              >
                {{ t('programComparePage.loadingMore') }}
              </span>
            </div>
          </div>
        </div>

        <div
          v-if="selectedIds.length < 2"
          class="alert alert-info"
          data-testid="program-compare-hint"
        >
          {{ t('programComparePage.hintChooseTwo') }}
        </div>

        <div v-else class="card">
          <div class="card-body p-0 d-none d-md-block">
            <div class="table-responsive">
              <table class="table table-bordered table-hover mb-0 align-middle" data-testid="program-compare-table">
                <thead class="seim-table-head">
                  <tr>
                    <th scope="col" class="text-muted small" style="min-width: 9rem">{{ t('programComparePage.colCriterion') }}</th>
                    <th v-for="p in selectedPrograms" :key="p.id" scope="col">
                      <div class="fw-semibold">{{ p.name }}</div>
                      <router-link
                        class="btn btn-sm btn-outline-primary mt-1"
                        :to="{ name: 'ApplicationNew', query: { program: p.id } }"
                      >
                        {{ t('programComparePage.apply') }}
                      </router-link>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th scope="row" class="small text-muted">{{ t('programComparePage.rowProgramDates') }}</th>
                    <td v-for="p in selectedPrograms" :key="`${p.id}-dates`" class="small">
                      {{ formatDate(p.start_date) }}{{ t('programComparePage.dateRangeSeparator') }}{{ formatDate(p.end_date) }}
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" class="small text-muted">{{ t('programComparePage.rowApplicationWindow') }}</th>
                    <td v-for="p in selectedPrograms" :key="`${p.id}-win`" class="small">
                      <div v-if="p.application_open_date || p.application_deadline">
                        <div v-if="p.application_open_date">
                          {{ t('programComparePage.windowOpens', { date: formatDate(p.application_open_date) }) }}
                        </div>
                        <div v-if="p.application_deadline">
                          {{ t('programComparePage.windowDeadline', { date: formatDate(p.application_deadline) }) }}
                        </div>
                      </div>
                      <span v-else class="text-muted">{{ t('programComparePage.windowNotSet') }}</span>
                      <div class="mt-1">
                        <span
                          class="badge"
                          :class="p.application_window_open ? 'bg-success' : 'bg-secondary'"
                        >
                          {{
                            p.application_window_open
                              ? t('programComparePage.acceptingApplications')
                              : t('programComparePage.notOpen')
                          }}
                        </span>
                      </div>
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" class="small text-muted">{{ t('programComparePage.rowMinGpa') }}</th>
                    <td v-for="p in selectedPrograms" :key="`${p.id}-gpa`">
                      {{ p.min_gpa != null ? p.min_gpa : t('programComparePage.emDash') }}
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" class="small text-muted">{{ t('programComparePage.rowLanguage') }}</th>
                    <td v-for="p in selectedPrograms" :key="`${p.id}-lang`" class="small">
                      <template v-if="p.required_language">
                        {{ p.required_language }}
                        <span v-if="p.min_language_level" class="badge bg-secondary">{{ p.min_language_level }}</span>
                      </template>
                      <span v-else class="text-muted">{{ t('programComparePage.emDash') }}</span>
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" class="small text-muted">{{ t('programComparePage.rowAgeRange') }}</th>
                    <td v-for="p in selectedPrograms" :key="`${p.id}-age`" class="small">
                      <template v-if="p.min_age != null || p.max_age != null">
                        {{ p.min_age != null ? p.min_age : t('programComparePage.emDash') }}
                        {{ t('programComparePage.dateRangeSeparator') }}
                        {{ p.max_age != null ? p.max_age : t('programComparePage.emDash') }}
                      </template>
                      <span v-else class="text-muted">{{ t('programComparePage.emDash') }}</span>
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" class="small text-muted">{{ t('programComparePage.rowRecurring') }}</th>
                    <td v-for="p in selectedPrograms" :key="`${p.id}-rec`">
                      {{ p.recurring ? t('programComparePage.recurringYes') : t('programComparePage.recurringNo') }}
                    </td>
                  </tr>
                  <tr>
                    <th scope="row" class="small text-muted align-top">{{ t('programComparePage.rowDescription') }}</th>
                    <td v-for="p in selectedPrograms" :key="`${p.id}-desc`" class="small text-muted">
                      {{ truncate(p.description, 280) }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div class="d-md-none p-3" data-testid="program-compare-mobile">
            <div v-for="p in selectedPrograms" :key="`mobile-${p.id}`" class="card mb-3">
              <div class="card-body">
                <h3 class="h6 mb-2">{{ p.name }}</h3>
                <dl class="row mb-3 small">
                  <dt class="col-5 text-muted">{{ t('programComparePage.rowProgramDates') }}</dt>
                  <dd class="col-7">{{ formatDate(p.start_date) }}{{ t('programComparePage.dateRangeSeparator') }}{{ formatDate(p.end_date) }}</dd>
                  <dt class="col-5 text-muted">{{ t('programComparePage.rowMinGpa') }}</dt>
                  <dd class="col-7">{{ p.min_gpa != null ? p.min_gpa : t('programComparePage.emDash') }}</dd>
                  <dt class="col-5 text-muted">{{ t('programComparePage.rowLanguage') }}</dt>
                  <dd class="col-7">{{ p.required_language || t('programComparePage.emDash') }}</dd>
                  <dt class="col-5 text-muted">{{ t('programComparePage.rowRecurring') }}</dt>
                  <dd class="col-7">{{ p.recurring ? t('programComparePage.recurringYes') : t('programComparePage.recurringNo') }}</dd>
                </dl>
                <router-link
                  class="btn btn-sm btn-outline-primary"
                  :to="{ name: 'ApplicationNew', query: { program: p.id } }"
                >
                  {{ t('programComparePage.apply') }}
                </router-link>
              </div>
            </div>
          </div>
        </div>
    </PageStateShell>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import api from '@/services/api'
import { useToast } from '@/composables/useToast'
import PageHeader from '@/components/PageHeader.vue'
import PageBreadcrumb from '@/components/PageBreadcrumb.vue'
import PageStateShell from '@/components/State/PageStateShell.vue'
import {
  parseCompareIdsFromQuery,
  compareIdsToQueryParam,
  MAX_COMPARE_PROGRAMS,
} from '@/utils/programCompareQuery'
import { formatDate as formatCalendarDate } from '@/utils/formatters'

const OPTIONS_PAGE_SIZE = 20
const SEARCH_DEBOUNCE_MS = 300
const QUERY_SYNC_DEBOUNCE_MS = 250

const route = useRoute()
const router = useRouter()
const { t, locale } = useI18n()
const { error: errorToast } = useToast()

const maxCompare = MAX_COMPARE_PROGRAMS
/** Paginated/search options shown in the picker. */
const optionPrograms = ref([])
/** Selected programs resolved by id (deep links + checkbox picks). */
const selectedDetails = ref([])
const loading = ref(true)
const loadError = ref('')
const optionsLoading = ref(false)
const hasMoreOptions = ref(false)
const optionPage = ref(1)
const searchQuery = ref('')
const selectedIds = ref([])
const initialCatalogEmpty = ref(false)

let querySyncTimer = null
let searchTimer = null
let isPageActive = true
let optionsRequestSeq = 0

const showEmptyCatalog = computed(
  () =>
    initialCatalogEmpty.value &&
    !loading.value &&
    !loadError.value &&
    !selectedIds.value.length &&
    !searchQuery.value.trim(),
)

const pickerPrograms = computed(() => {
  const seen = new Set()
  const rows = []
  for (const p of selectedDetails.value) {
    if (p?.id == null || seen.has(p.id)) continue
    seen.add(p.id)
    rows.push(p)
  }
  for (const p of optionPrograms.value) {
    if (p?.id == null || seen.has(p.id)) continue
    seen.add(p.id)
    rows.push(p)
  }
  return rows
})

const selectedPrograms = computed(() => {
  const map = new Map()
  for (const p of selectedDetails.value) {
    if (p?.id != null) map.set(p.id, p)
  }
  for (const p of optionPrograms.value) {
    if (p?.id != null && !map.has(p.id)) map.set(p.id, p)
  }
  return selectedIds.value.map((id) => map.get(id)).filter(Boolean)
})

function formatDate(d) {
  return formatCalendarDate({
    dateString: d,
    locale: locale.value,
    fallback: t('programComparePage.emDash'),
  })
}

function truncate(text, len) {
  if (!text) return t('programComparePage.emDash')
  const s = String(text).trim()
  if (s.length <= len) return s
  return `${s.slice(0, len)}…`
}

function rememberSelectedProgram(program) {
  if (!program?.id) return
  if (selectedDetails.value.some((p) => p.id === program.id)) return
  selectedDetails.value = [...selectedDetails.value, program]
}

function toggleId(id, checked) {
  if (checked) {
    if (selectedIds.value.includes(id)) return
    if (selectedIds.value.length >= maxCompare) return
    selectedIds.value = [...selectedIds.value, id]
    const fromOptions = optionPrograms.value.find((p) => p.id === id)
    if (fromOptions) rememberSelectedProgram(fromOptions)
  } else {
    selectedIds.value = selectedIds.value.filter((x) => x !== id)
    selectedDetails.value = selectedDetails.value.filter((p) => p.id !== id)
  }
}

function clearSelection() {
  selectedIds.value = []
  selectedDetails.value = []
}

function clearQuerySyncTimer() {
  if (querySyncTimer != null) {
    clearTimeout(querySyncTimer)
    querySyncTimer = null
  }
}

function clearSearchTimer() {
  if (searchTimer != null) {
    clearTimeout(searchTimer)
    searchTimer = null
  }
}

function canSyncQuery() {
  return isPageActive && route.name === 'ProgramCompare'
}

async function fetchOptionsPage({ page = 1, append = false } = {}) {
  const seq = ++optionsRequestSeq
  optionsLoading.value = true
  try {
    const params = {
      is_active: true,
      ordering: 'name',
      page,
      page_size: OPTIONS_PAGE_SIZE,
    }
    const q = searchQuery.value.trim()
    if (q) params.search = q
    const { data } = await api.get('/api/programs/', { params })
    if (seq !== optionsRequestSeq || !isPageActive) return
    const chunk = data.results ?? data ?? []
    optionPrograms.value = append ? [...optionPrograms.value, ...chunk] : chunk
    hasMoreOptions.value = Boolean(data.next)
    optionPage.value = page
  } finally {
    if (seq === optionsRequestSeq) optionsLoading.value = false
  }
}

async function fetchProgramsByIds(ids) {
  const unique = [...new Set((ids || []).filter(Boolean))]
  if (!unique.length) return []
  const results = await Promise.all(
    unique.map(async (id) => {
      try {
        const { data } = await api.get(`/api/programs/${id}/`)
        return data
      } catch {
        return null
      }
    }),
  )
  return results.filter(Boolean)
}

async function loadMoreOptions() {
  if (!hasMoreOptions.value || optionsLoading.value) return
  await fetchOptionsPage({ page: optionPage.value + 1, append: true })
}

function onSearchInput() {
  clearSearchTimer()
  searchTimer = setTimeout(() => {
    searchTimer = null
    if (!isPageActive) return
    fetchOptionsPage({ page: 1, append: false })
  }, SEARCH_DEBOUNCE_MS)
}

onMounted(async () => {
  loading.value = true
  loadError.value = ''
  try {
    const fromQuery = parseCompareIdsFromQuery(route.query)
    const [, selected] = await Promise.all([
      fetchOptionsPage({ page: 1, append: false }),
      fromQuery.length ? fetchProgramsByIds(fromQuery) : Promise.resolve([]),
    ])
    if (!isPageActive) return
    selectedDetails.value = selected
    const validIds = new Set(selected.map((p) => p.id))
    selectedIds.value = fromQuery.filter((id) => validIds.has(id))
    initialCatalogEmpty.value =
      !optionPrograms.value.length && !selectedIds.value.length && !searchQuery.value.trim()
  } catch (e) {
    console.error(e)
    loadError.value = t('programComparePage.loadError')
    errorToast(loadError.value)
  } finally {
    loading.value = false
  }
})

onBeforeUnmount(() => {
  isPageActive = false
  clearQuerySyncTimer()
  clearSearchTimer()
})

watch(
  selectedIds,
  (ids) => {
    clearQuerySyncTimer()
    querySyncTimer = setTimeout(() => {
      querySyncTimer = null
      if (!canSyncQuery()) return
      const next = { ...route.query }
      const param = compareIdsToQueryParam(ids)
      if (param) next.ids = param
      else delete next.ids
      router.replace({ query: next })
    }, QUERY_SYNC_DEBOUNCE_MS)
  },
  { deep: true },
)
</script>

<style scoped>
.program-compare-page {
  background-color: var(--seim-app-bg, #f8f9fa);
}

.program-picker-scroll {
  max-height: 16rem;
  overflow-y: auto;
}
</style>
