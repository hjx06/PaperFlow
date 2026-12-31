import { defineStore } from "pinia";
export const useReviewQuestion = defineStore("reviewQuestion", {
  state: () => ({ paper: 0, text: "" }),
});
