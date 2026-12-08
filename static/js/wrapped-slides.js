// Wrapped (apps.wrapped, docs/WRAPPED.md) - the slideshow and the share
// buttons. A file of its own, loaded before Alpine, for the same reason
// as dashboard-carousel.js: CSP has no 'unsafe-inline' for scripts.
//
// The slides never advance by themselves: a story you can't stop fails
// WCAG 2.2.2, and a year's figures deserve as long a look as anyone
// wants. Tap the right two thirds (or swipe left, or press ->) for the
// next slide, the left third (swipe right, <-) for the previous one.

function ironstackWrappedSlides() {
  return {
    index: 0,
    total: 0,
    slides: [],
    touchX: null,
    init() {
      this.slides = Array.from(this.$el.querySelectorAll("[data-slide]"));
      this.total = this.slides.length;
      this.show(0);
    },
    show(i) {
      this.index = Math.max(0, Math.min(i, this.total - 1));
      this.slides.forEach((slide, n) => {
        slide.hidden = n !== this.index;
      });
    },
    next() {
      this.show(this.index + 1);
    },
    prev() {
      this.show(this.index - 1);
    },
    tap(event) {
      const box = event.currentTarget.getBoundingClientRect();
      if (event.clientX - box.left < box.width / 3) {
        this.prev();
      } else {
        this.next();
      }
    },
    touchStart(event) {
      this.touchX = event.changedTouches[0].clientX;
    },
    touchEnd(event) {
      if (this.touchX === null) return;
      const dx = event.changedTouches[0].clientX - this.touchX;
      this.touchX = null;
      if (Math.abs(dx) < 40) return;
      dx < 0 ? this.next() : this.prev();
    },
  };
}

// The share card: the native share sheet with the PNG itself where the
// browser can share files (phones - straight into a story), otherwise
// just the Download link next to it. Also the public link's Copy button.
function ironstackWrappedShare(imageUrl, filename) {
  return {
    canShare: false,
    busy: false,
    copied: false,
    error: "",
    init() {
      if (!imageUrl || !navigator.canShare || typeof File === "undefined") return;
      const probe = new File([""], filename, { type: "image/png" });
      this.canShare = navigator.canShare({ files: [probe] });
    },
    async shareImage() {
      this.busy = true;
      this.error = "";
      try {
        const response = await fetch(imageUrl, { credentials: "same-origin" });
        if (!response.ok) throw new Error(String(response.status));
        const blob = await response.blob();
        const file = new File([blob], filename, { type: "image/png" });
        await navigator.share({ files: [file] });
      } catch (err) {
        // Closing the share sheet is not an error.
        if (err && err.name !== "AbortError") {
          // Translated in the template (data-share-error).
          this.error = this.$root.dataset.shareError;
        }
      } finally {
        this.busy = false;
      }
    },
    async copyLink(url) {
      try {
        await navigator.clipboard.writeText(url);
        this.copied = true;
        setTimeout(() => {
          this.copied = false;
        }, 3000);
      } catch (err) {
        const input = this.$root.querySelector("input[readonly]");
        if (input) input.select();
      }
    },
  };
}
