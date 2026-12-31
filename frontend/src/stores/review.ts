import { defineStore } from "pinia";
export const useReviewQuestion = defineStore("reviewQuestion", {
  state: () => ({ papers: "", paper: 0, text: "" }),
});
