<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef } from "vue";
import { ArrowUpLeft, Copy, Square, RotateCcw, MessageSquarePlus } from "lucide-vue-next";
import { actions, aiStatus, generate, type Action, type Availability } from "@/api/ai";
import type { Location } from "@/api/reader";
import { ApiError } from "@/api/http";
const props = defineProps<{ id: number; signal: AbortSignal }>();
const emit = defineEmits<{
  locate: [location: Location];
  save: [location: Location, text: string];
  notice: [message: string];
}>();
const info = ref<Availability>(),
  configError = ref(""),
  source = shallowRef<Location>(),
  root = ref<HTMLElement>();
const action = ref<Action>("translate"),
  target = ref("中文"),
  question = ref(""),
  answer = ref(""),
  error = ref(""),
  tokens = ref<number | null>(null);
const states = {
  preview: "待确认",
  waiting: "等待首字…",
  streaming: "正在生成…",
  completed: "已完成",
  stopped: "已停止 · 回答未完成",
  failed: "生成失败",
  truncated: "达到输出上限 · 回答未完成",
};
const state = ref<keyof typeof states>("preview");
const active = computed(() => state.value === "waiting" || state.value === "streaming");
const size = (s: string) => Array.from(s).length;
const invalid = computed(() => {
  if (!info.value?.configured || !source.value) return "";
  if (size(source.value.quote) > info.value.selection_limit)
    return "请重新选择不超过 " + info.value.selection_limit + " 字的文字";
  if (action.value === "ask" && size(question.value.trim()) > info.value.question_limit)
    return "问题过长，请精简";
  return "";
});
let controller: AbortController | undefined,
  frame = 0,
  pending = "";
async function check() {
  configError.value = "";
  try {
    info.value = await aiStatus();
  } catch {
    configError.value = "无法读取配置";
  }
}
onMounted(check);
function flush() {
  cancelAnimationFrame(frame);
  frame = 0;
  answer.value += pending;
  pending = "";
}
function stop() {
  if (!controller) return;
  controller.abort();
  controller = undefined;
  flush();
  state.value = "stopped";
}
props.signal.addEventListener("abort", stop);
onBeforeUnmount(() => {
  stop();
  props.signal.removeEventListener("abort", stop);
});
function preview(task: Action) {
  stop();
  action.value = task;
  state.value = "preview";
  error.value = "";
  answer.value = "";
  tokens.value = null;
  nextTick(() => {
    root.value?.closest(".rside")?.scrollTo(0, 0);
    (root.value?.querySelector("textarea") || root.value)?.focus({ preventScroll: true });
  });
}
function select(loc: Location, task: Action) {
  source.value = loc;
  question.value = "";
  preview(task);
}
defineExpose({ select });
async function send() {
  const loc = source.value;
  if (active.value || !loc || !info.value?.configured || invalid.value || props.signal.aborted)
    return;
  const task = action.value;
  if (task === "ask" && !question.value.trim()) return;
  const current = (controller = new AbortController());
  state.value = "waiting";
  try {
    const result = await generate(
      props.id,
      {
        page: loc.page,
        quote: loc.quote,
        question: task === "ask" ? question.value.trim() : undefined,
        target: target.value,
        action: task,
        confirmed: true,
      },
      current.signal,
      (text) => {
        if (current !== controller) return;
        state.value = "streaming";
        pending += text;
        if (!frame) frame = requestAnimationFrame(flush);
      },
    );
    if (current !== controller) return;
    tokens.value = result.tokens;
    state.value = result.truncated ? "truncated" : "completed";
  } catch (e) {
    if (current !== controller) return;
    error.value =
      e instanceof ApiError
        ? e.message
        : e instanceof TypeError || e instanceof SyntaxError
          ? "网络或响应异常，回答未完成"
          : (e as Error).message;
    state.value = "failed";
  } finally {
    if (current === controller) {
      flush();
      controller = undefined;
    }
  }
}
async function copy() {
  try {
    await navigator.clipboard.writeText(answer.value);
    emit("notice", "回答已复制");
  } catch {
    emit("notice", "请选中回答后手动复制");
  }
}
</script>
<template>
  <div ref="root" class="assist" tabindex="-1" @keydown.esc="active && stop()">
    <div v-if="configError || !info?.configured" class="aiHint">
      {{
        configError ||
        (info ? "AI 未配置，请联系管理员检查 DeepSeek 密钥和模型。" : "正在读取配置…")
      }}
      <button v-if="info || configError" @click="check">重新检测</button>
    </div>
    <p v-if="!source">在正文中选取文字，再选择翻译、解释、概括或提问。仅在你确认后发送。</p>
    <template v-else>
      <div class="aiLine">
        <button @click="emit('locate', source)">
          <ArrowUpLeft />
          返回原文
        </button>
        <span>第 {{ source.page }} 页</span>
      </div>
      <details :key="source.quote + state" :open="state === 'preview'">
        <summary>选段 · {{ size(source.quote) }} 字</summary>
        <blockquote>{{ source.quote }}</blockquote>
      </details>
      <div class="aiActions">
        <button
          v-for="(name, key) in actions"
          :key="key"
          :aria-pressed="action === key"
          :disabled="active"
          @click="preview(key)"
        >
          {{ name }}
        </button>
      </div>
      <form v-if="state === 'preview'" @submit.prevent="send">
        <label v-if="action === 'ask'">
          针对选段提问
          <textarea
            v-model="question"
            rows="3"
            placeholder="这段文字的依据是什么？"
            required
          ></textarea>
          <small>{{ size(question.trim()) }} / {{ info?.question_limit }}</small>
        </label>
        <label class="aiLine">
          输出语言
          <select v-model="target">
            <option>中文</option>
            <option>英文</option>
          </select>
        </label>
        <p>
          确认后将以上选段{{ action === "ask" ? "和问题" : "" }}发送至 DeepSeek。不会发送
          PDF、其他段落或批注。调用可能产生费用。
        </p>
        <p v-if="invalid" role="alert">{{ invalid }}</p>
        <div class="aiLine">
          <button
            type="button"
            @click="
              source = undefined;
              question = '';
            "
          >
            取消
          </button>
          <button
            class="aiSubmit"
            :disabled="
              !info?.actions.includes(action) || !!invalid || (action === 'ask' && !question.trim())
            "
          >
            确认发送
          </button>
        </div>
      </form>
      <template v-else>
        <p v-if="action === 'ask'" class="askText">{{ question }}</p>
        <div class="aiLine">
          <strong>{{ actions[action] }} · {{ target }}</strong>
          <button v-if="active" @click="stop">
            <Square />
            停止生成
          </button>
        </div>
        <div class="answer">{{ answer }}</div>
        <div role="status">
          {{ states[state] }}
          <span v-if="error">· {{ error }}</span>
        </div>
        <div v-if="!active" class="aiTools">
          <button v-if="answer" @click="copy">
            <Copy />
            复制
          </button>
          <button @click="preview(action)">
            <RotateCcw />
            {{ state === "failed" ? "重试" : "重新生成" }}
          </button>
          <button v-if="answer" @click="emit('save', source, answer)">
            <MessageSquarePlus />
            保存为批注
          </button>
        </div>
        <small v-if="!active">Token {{ tokens ?? "未返回" }} · 生成内容请核对原文</small>
      </template>
    </template>
  </div>
</template>
<style scoped>
.assist {
  font-size: 14px;
  line-height: 1.7;
  outline: none;
}
.assist p,
.assist small,
.assist summary,
.assist [role="status"],
.aiHint,
.aiLine span {
  color: var(--muted);
  font-size: 13px;
  margin: 14px 0;
}
.assist button,
.aiTools,
.aiActions,
.aiLine {
  display: flex;
  gap: 5px;
  align-items: center;
}
.assist button {
  color: var(--accent);
  padding: 5px 2px;
  font-weight: 500;
  font-size: 13px;
}
.assist button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.assist .aiSubmit {
  background: var(--accent);
  color: var(--surface);
  padding: 7px 16px;
  border-radius: 5px;
}
.aiLine,
.aiActions {
  justify-content: space-between;
  margin: 16px 0;
}
.assist summary {
  cursor: pointer;
  margin-bottom: 6px;
}
.assist blockquote {
  max-height: 24vh;
  overflow: auto;
  border-left: 2px solid var(--amber);
  font: 16px/1.55 var(--serif);
  padding-left: 12px;
  white-space: pre-wrap;
  user-select: text;
}
.aiActions {
  border-block: 1px solid var(--line);
  padding: 5px 0;
}
.aiActions button {
  flex: 1;
  justify-content: center;
  color: var(--muted);
}
.aiActions [aria-pressed="true"] {
  background: var(--hit);
  color: var(--amber);
  font-weight: 600;
}
.assist strong {
  font: 600 18px var(--serif);
}
.assist .answer {
  white-space: pre-wrap;
  font: 17px/1.85 var(--serif);
  user-select: text;
}
.aiTools {
  border-top: 1px solid var(--line);
  padding: 10px 0;
  flex-wrap: wrap;
  justify-content: space-between;
}
.assist textarea {
  width: 100%;
  margin-top: 6px;
}
.assist select {
  width: auto;
  padding: 4px 10px;
}
.assist .askText {
  color: var(--text);
  border-bottom: 1px solid var(--line);
  padding-bottom: 12px;
}
.assist [role="alert"] {
  color: var(--amber);
}
</style>
