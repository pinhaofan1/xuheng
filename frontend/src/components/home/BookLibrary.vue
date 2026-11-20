<script setup lang="ts">
import { computed, ref } from 'vue'
import { chapterApi } from '@/api/chapter'
import { useRouter } from 'vue-router'
import { useMessage } from 'naive-ui'
import { formatApiError } from '@/utils/apiError'
import AppIcon from '@/components/layout/AppIcon.vue'
export interface LibraryBook { slug: string; title: string; stage: string; stage_label: string; genre: string; premise: string; chapter_count?: number; target_chapters?: number; word_count?: number }
const props=defineProps<{books:LibraryBook[];busy?:boolean;showCover?:boolean}>()
defineEmits<{open:[slug:string];delete:[slug:string]}>()
const router=useRouter(), message=useMessage()
const opening=ref('')
const total=computed(()=>props.books.length)
const shelves = computed(() => {
  const [lead, ...rest] = props.books
  return props.showCover && lead
    ? [{ name: 'featured', books: [lead] }, { name: 'index', books: rest }]
    : [{ name: 'index', books: props.books }]
})
const cleanPremise=(text:string)=>text.replace(/【[^】]*】/g,'').trim() || '故事从这里开始。进入工作台完善人物、世界观与章节。'
async function reviewBook(book:LibraryBook){
 opening.value=book.slug
 try{
  const chapters=await chapterApi.listChapters(book.slug)
  const latest=[...chapters].sort((a,b)=>b.number-a.number)[0]
  if(!latest){message.info('请先在创作工作台保存一章正文，再开始审校');return}
  await router.push(`/book/${book.slug}/review/${latest.number}`)
 }catch(error){message.error(formatApiError(error,'无法打开章节，请稍后重试'))}
 finally{opening.value=''}
}
</script>
<template>
  <div class="book-library" :class="{ 'with-cover': showCover, 'multiple-books': total > 1 }" :aria-label="`${total} 部作品`">
    <div v-for="shelf in shelves" v-show="shelf.books.length" :key="shelf.name" :class="`shelf-${shelf.name}`">
      <p v-if="showCover && shelf.name === 'index'" class="shelf-heading">书目 <span>{{ shelf.books.length }} 部</span></p>
      <article v-for="(book, index) in shelf.books" :key="book.slug" class="library-book">
        <button
          v-if="shelf.name === 'featured'"
          class="book-cover"
          type="button"
          :disabled="busy"
          :aria-label="`打开《${book.title}》`"
          @click="$emit('open', book.slug)"
        >
          <span class="cover-edition" aria-hidden="true">叙衡手稿 / 01</span>
          <span class="cover-title" aria-hidden="true">{{ book.title }}</span>
          <span class="cover-edition" aria-hidden="true">{{ book.genre || '小说' }}</span>
        </button>
        <div v-else class="book-folio" aria-hidden="true">{{ String(index + (showCover ? 2 : 1)).padStart(2, '0') }}</div>

        <div class="book-information">
          <p class="book-label"><span>{{ book.stage_label || '创作中' }}</span><span v-if="book.genre">{{ book.genre }}</span></p>
          <h3><button type="button" @click="$emit('open', book.slug)">{{ book.title }}</button></h3>
          <p class="book-premise">{{ cleanPremise(book.premise) }}</p>
        </div>

        <div class="book-controls">
          <div class="book-metadata">
            <span>{{ book.chapter_count || 0 }}<template v-if="book.target_chapters"> / {{ book.target_chapters }}</template> 章</span>
            <span>{{ (book.word_count || 0).toLocaleString('zh-CN') }} 字</span>
            <n-dropdown trigger="click" :options="[{ label: '删除作品', key: 'delete' }]" @select="$emit('delete', book.slug)">
              <button type="button" class="book-more" :disabled="busy" :aria-label="`管理《${book.title}》`">
                <AppIcon name="more" />
              </button>
            </n-dropdown>
          </div>
          <div class="book-card-actions">
            <n-button secondary :disabled="busy" @click="$emit('open', book.slug)">
              <template #icon><AppIcon name="write" :size="16" /></template>
              继续创作
            </n-button>
            <n-button quaternary :disabled="busy || !!opening" @click="reviewBook(book)">
              <template #icon><AppIcon name="review" :size="16" /></template>
              {{ opening === book.slug ? '加载中…' : '审校' }}
            </n-button>
          </div>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.book-library.with-cover {
  display: grid;
  gap: clamp(1.25rem, 3vw, 3rem);
}

.book-library.with-cover.multiple-books {
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr);
}

.shelf-index { border-top: 1px solid var(--app-border-strong); }

.shelf-heading {
  display: flex;
  justify-content: space-between;
  margin: 0;
  padding: 8px 0;
  border-bottom: 1px solid var(--app-border);
  font-weight: 700;
}

.shelf-heading span { color: var(--app-text-muted); font-size: 12px; font-weight: 400; }

.library-book {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) auto;
  align-items: center;
  gap: 24px;
  padding: 12px 4px;
  border-bottom: 1px solid var(--app-border);
  transition: background-color .16s;
}

.library-book:hover { background: var(--app-surface-subtle); }

.book-folio {
  align-self: start;
  padding-block-start: 5px;
  color: var(--color-brand);
  font: italic 20px/1 Georgia, serif;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}

.book-information,
.book-controls { min-width: 0; }

.book-label,
.book-metadata {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  color: var(--app-text-secondary);
  font-size: 12px;
  margin: 0;
}

.book-label span:first-child {
  color: var(--color-brand);
  font-weight: 600;
}

.book-label span { overflow-wrap: anywhere; }

.book-information h3 {
  margin: 5px 0 7px;
  font: 700 clamp(19px, 2vw, 25px)/1.4 var(--xh-font-manuscript);
}

.book-information h3 button,
.book-more {
  border: 0;
  background: none;
  color: inherit;
  cursor: pointer;
}

.book-information h3 button {
  font: inherit;
  padding: 0;
  text-align: start;
  overflow-wrap: anywhere;
}

.book-information h3 button:hover { color: var(--color-brand); }

.book-premise {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  overflow-wrap: anywhere;
  margin: 0;
  color: var(--app-text-secondary);
  font-size: 13px;
  line-height: 1.75;
}

.book-controls {
  display: grid;
  justify-items: end;
  gap: 14px;
}

.shelf-featured .library-book {
  grid-template-columns: minmax(0, .95fr) minmax(0, 1fr);
  align-content: center;
  column-gap: clamp(1rem, 2vw, 2rem);
  row-gap: 14px;
  max-inline-size: 47rem;
  padding: 0;
  border: 0;
  background: transparent;
}

.shelf-featured .book-information { align-self: end; }
.shelf-featured .book-controls { align-self: start; justify-items: start; }
.shelf-featured h3 { font-size: clamp(1.5rem, 1rem + 1.3vw, 2.45rem); }
.shelf-featured .book-premise { -webkit-line-clamp: 4; }
.shelf-featured .book-card-actions :deep(.n-button:first-child) {
  background: var(--color-brand);
  color: white;
}
.shelf-featured .book-card-actions :deep(.n-button:first-child:hover) { background: var(--color-brand-hover); }
:global(.dark) .shelf-featured .book-card-actions :deep(.n-button:first-child) { color: #151222; }

.book-cover {
  grid-row: span 2;
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: start;
  gap: 12px;
  inline-size: 100%;
  max-inline-size: 21rem;
  aspect-ratio: 3 / 4;
  padding: clamp(12px, 1.45vw, 24px);
  border: 1px solid #294654;
  border-inline-start: 6px solid #14242e;
  background: #203641 url('./cover-woodcut.svg') center / cover no-repeat;
  color: #fff3d8;
  box-shadow: 6px 7px 0 var(--app-border);
  text-align: start;
  cursor: pointer;
}

.book-cover::after {
  content: '';
  position: absolute;
  inset: 6px;
  border: 1px solid #e8bf8c60;
  pointer-events: none;
}

.book-cover:hover { box-shadow: 8px 9px 0 var(--app-border-strong); }
.cover-edition { font-size: 11px; letter-spacing: .09em; }
.cover-title {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
  overflow-wrap: anywhere;
  max-inline-size: 74%;
  font: 700 clamp(1rem, .7rem + 1.35vw, 2rem)/1.26 var(--xh-font-manuscript);
  text-shadow: 0 1px 3px #14242e;
}

.with-cover .shelf-index .library-book { grid-template-columns: 28px minmax(0, 1fr); gap: 8px 10px; }
.with-cover .shelf-index .book-controls { grid-column: 2; justify-items: start; gap: 4px; }
.with-cover .shelf-index .book-premise { -webkit-line-clamp: 1; }

.book-metadata { font-variant-numeric: tabular-nums; }

.book-more {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 4px;
}

.book-more:hover { background: var(--color-brand-light); }

.book-card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.book-card-actions :deep(.n-button) { min-height: 36px; }

button:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 3px;
}

button:disabled { cursor: default; }

@media (max-width: 1060px) {
  .book-library.with-cover.multiple-books { grid-template-columns: minmax(0, 1fr); }
  .shelf-featured .library-book { max-inline-size: 36rem; }
}

@media (max-width: 600px) {
  .library-book { grid-template-columns: 28px minmax(0, 1fr); gap: 8px 10px; }
  .book-controls {
    grid-column: 2;
    justify-items: start;
    gap: 6px;
  }
  .shelf-featured .library-book { grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); }
  .shelf-featured .book-controls { grid-column: auto; }
  .book-cover { align-self: start; }
}

@media (prefers-reduced-motion: reduce) {
  .library-book { transition: none; }
}
</style>
