import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { ApiError, request, setTokenProvider, invalidateRequests } from "@/api/http";
import { useReviewQuestion } from "./review";
import { useRetrieval } from "./retrieval";
import { useLibrary } from "./library";
import { useUi } from "./ui";
import type { Options, Person, Ticket, Identity } from "@/types/account";
import { ElMessage } from "element-plus";
import "element-plus/es/components/message/style/css";

export const useAuth = defineStore("auth", () => {
  const ui = useUi();
  const user = ref<Person>(),
    token = ref<string>(),
    options = ref<Options>(),
    ready = ref(false),
    saving = ref(false);
  const admin = computed(() => user.value?.role === "admin");
  const channel = new BroadcastChannel("paperflow-session");
  let pending: Promise<boolean> | undefined;
  let generation = 0;
  function clear() {
    generation++;
    invalidateRequests();
    useLibrary().reset();
    useRetrieval().$reset();
    useReviewQuestion().$reset();
    sessionStorage.removeItem("paperflow-back");
    for (const key of Object.keys(sessionStorage))
      if (key.startsWith("pf-review-")) sessionStorage.removeItem(key);
    token.value = undefined;
    user.value = undefined;
    options.value = undefined;
    ui.theme = localStorage.theme || "light";
    ui.collapsed = false;
    ui.drawer = false;
  }
  function apply(data: Identity) {
    user.value = data.user;
    options.value = data.settings;
    ui.theme = data.settings.theme;
    ui.collapsed = data.settings.compact;
  }
  function accept(data: Ticket) {
    token.value = data.access_token;
    apply(data);
  }
  // 同一页复用同一个刷新任务，跨标签页通过浏览器锁串行轮换 HttpOnly Cookie。
  async function exclusive<T>(action: () => Promise<T>): Promise<T> {
    if (navigator.locks) return await navigator.locks.request("paperflow-refresh", action);
    return action();
  }
  function refresh(): Promise<boolean> {
    if (pending) return pending;
    const start = generation;
    pending = exclusive(async () => {
      if (start !== generation) return false;
      try {
        const data = await request<Ticket | null>({ url: "/auth/refresh", method: "POST" });
        if (start !== generation) return false;
        if (data && (!user.value || user.value.id === data.user.id)) {
          accept(data);
          return true;
        }
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 401)) {
          if (!ready.value) ElMessage.error("暂时无法恢复登录，请检查网络");
          else throw e;
        }
      }
      if (start === generation) {
        const expired = !!user.value;
        clear();
        if (expired) location.replace("/login?expired=1");
      }
      return false;
    }).finally(() => {
      ready.value = true;
      pending = undefined;
    });
    return pending;
  }
  setTokenProvider(() => token.value, refresh);
  channel.onmessage = () => {
    clear();
    location.reload();
  };
  async function register(username: string, email: string, password: string) {
    await request({ url: "/auth/register", method: "POST", data: { username, email, password } });
  }
  async function login(account: string, password: string, remember: boolean) {
    const data = await exclusive(() =>
      request<Ticket>({
        url: "/auth/login",
        method: "POST",
        data: { account, password, remember },
      }),
    );
    clear();
    accept(data);
    channel.postMessage("changed");
  }
  async function logout() {
    await exclusive(() => request({ url: "/auth/logout", method: "POST" }));
    clear();
    channel.postMessage("changed");
  }
  async function load() {
    const start = generation;
    const data = await request<Identity>({ url: "/auth/me" });
    if (start === generation && user.value?.id === data.user.id) {
      user.value = data.user;
      options.value = data.settings;
      ui.theme = data.settings.theme;
    }
  }
  async function profile(nickname: string, bio: string) {
    user.value = await request<Person>({
      url: "/users/me",
      method: "PATCH",
      data: { nickname, bio },
    });
  }
  async function save(data: Partial<Options>) {
    if (saving.value) return;
    if (!user.value) {
      if (data.theme) {
        ui.theme = data.theme;
        localStorage.theme = data.theme;
      }
      return;
    }
    saving.value = true;
    try {
      const prefs = await request<Options>({ url: "/users/me/settings", method: "PATCH", data });
      options.value = prefs;
      ui.theme = prefs.theme;
      if ("compact" in data) ui.collapsed = prefs.compact;
      ElMessage.success("偏好已保存");
    } catch (e) {
      ElMessage.error((e as Error).message);
    } finally {
      saving.value = false;
    }
  }
  async function password(current_password: string, new_password: string) {
    // 受保护请求可能需要续签，不在这里持有刷新锁，以免等待自身释放。
    await request({
      url: "/users/me/password",
      method: "PUT",
      data: { current_password, new_password },
    });
    clear();
    channel.postMessage("changed");
  }
  return {
    user,
    token,
    options,
    ready,
    admin,
    saving,
    register,
    login,
    logout,
    refresh,
    load,
    profile,
    save,
    password,
  };
});
