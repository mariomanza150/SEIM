<template>
  <nav v-if="count > pageSize" :aria-label="ariaLabel" class="seim-pagination">
    <ul
      class="pagination justify-content-center flex-wrap mb-0"
      :class="[ulClass, { 'seim-pagination__list--compact': isCompact }]"
    >
      <li class="page-item" :class="{ disabled: !canGoPrevious }">
        <button
          type="button"
          class="page-link seim-pagination__link"
          :disabled="!canGoPrevious"
          :aria-label="t('pagination.previous')"
          data-testid="pagination-previous"
          @click="emitPageChange(currentPage - 1)"
        >
          {{ t('pagination.previous') }}
        </button>
      </li>

      <template v-if="isCompact">
        <li class="page-item active" aria-current="page">
          <span
            class="page-link seim-pagination__link seim-pagination__status"
            data-testid="pagination-status"
          >
            {{ t('pagination.pageOf', { page: safePage, total: totalPages }) }}
          </span>
        </li>
      </template>
      <template v-else>
        <li
          v-for="(item, idx) in pageItems"
          :key="item.type === 'page' ? item.page : `e-${idx}`"
          class="page-item"
          :class="{
            active: item.type === 'page' && item.page === currentPage,
            disabled: item.type === 'ellipsis',
          }"
        >
          <span v-if="item.type === 'ellipsis'" class="page-link seim-pagination__link" aria-hidden="true">…</span>
          <button
            v-else
            type="button"
            class="page-link seim-pagination__link"
            :aria-label="t('pagination.pageNumberAria', { n: item.page })"
            :aria-current="item.page === currentPage ? 'page' : undefined"
            @click="emitPageChange(item.page)"
          >
            {{ item.page }}
          </button>
        </li>
      </template>

      <li class="page-item" :class="{ disabled: !canGoNext }">
        <button
          type="button"
          class="page-link seim-pagination__link"
          :disabled="!canGoNext"
          :aria-label="t('pagination.next')"
          data-testid="pagination-next"
          @click="emitPageChange(currentPage + 1)"
        >
          {{ t('pagination.next') }}
        </button>
      </li>
    </ul>
  </nav>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, toRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { usePagination } from '@/composables/usePagination'

const COMPACT_MQ = '(max-width: 767.98px)'

const props = defineProps({
  count: { type: Number, required: true },
  pageSize: { type: Number, required: true },
  currentPage: { type: Number, required: true },
  canGoNext: { type: Boolean, default: true },
  canGoPrevious: { type: Boolean, default: true },
  ariaLabel: { type: String, default: '' },
  ulClass: { type: String, default: '' },
  maxPageButtons: { type: Number, default: 7 },
  /** Force compact layout in tests; omit to follow viewport. */
  forceCompact: { type: Boolean, default: undefined },
})

const emit = defineEmits(['page-change'])

const { t } = useI18n()
const mediaCompact = ref(false)
let mediaQuery

const isCompact = computed(() =>
  typeof props.forceCompact === 'boolean' ? props.forceCompact : mediaCompact.value,
)

const { pageItems, totalPages } = usePagination({
  count: toRef(props, 'count'),
  pageSize: toRef(props, 'pageSize'),
  currentPage: toRef(props, 'currentPage'),
  maxPageButtons: props.maxPageButtons,
})

const safePage = computed(() => Math.min(Math.max(1, props.currentPage), totalPages.value))

function syncCompact() {
  mediaCompact.value = Boolean(mediaQuery?.matches)
}

onMounted(() => {
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    mediaQuery = window.matchMedia(COMPACT_MQ)
    syncCompact()
    mediaQuery.addEventListener?.('change', syncCompact)
  }
})

onBeforeUnmount(() => {
  mediaQuery?.removeEventListener?.('change', syncCompact)
})

function emitPageChange(page) {
  const next = Math.min(Math.max(1, page), totalPages.value)
  if (next === safePage.value) return
  emit('page-change', next)
}
</script>

<style scoped>
.seim-pagination__link {
  min-width: 2.75rem;
  min-height: 2.75rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
}

.seim-pagination__status {
  white-space: nowrap;
  min-width: auto;
  padding-inline: 0.75rem;
}

.seim-pagination__list--compact {
  gap: 0.25rem;
}
</style>
