chrome.downloads.onCreated.addListener((item) => {
  if (item.url && item.url.startsWith("http")) {
    chrome.downloads.cancel(item.id);
    chrome.tabs.create({ url: "plexolite://" + encodeURIComponent(item.url) });
  }
});
