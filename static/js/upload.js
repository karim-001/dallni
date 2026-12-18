// زرار اختيار صور بالعربي + معاينة الصور قبل الرفع.
// من غير JavaScript الحقل العادي بتاع المتصفح بيفضل شغال.
document.querySelectorAll('input[type="file"][accept^="image"]').forEach(function (input) {
  var multiple = input.multiple;
  var max = parseInt(input.dataset.max || (multiple ? "3" : "1"), 10);
  var wrap = document.createElement("div");
  wrap.className = "picker";
  var button = document.createElement("label");
  button.className = "btn btn--ghost picker__btn";
  button.htmlFor = input.id;
  button.textContent = multiple ? "اختار صور" : "اختار صورة";
  var status = document.createElement("span");
  status.className = "picker__status";
  status.textContent = "مفيش صور متختارة";
  var previews = document.createElement("div");
  previews.className = "picker__previews";
  input.parentNode.insertBefore(wrap, input);
  wrap.append(input, button, status, previews);
  input.classList.add("picker__input");

  input.addEventListener("change", function () {
    previews.textContent = "";
    var files = Array.prototype.slice.call(input.files || []);
    if (!files.length) {
      status.textContent = "مفيش صور متختارة";
      return;
    }
    status.textContent = files.length > max
      ? "اخترت " + files.length + " صور، والأقصى " + max
      : files.length === 1 ? "اخترت صورة واحدة" : files.length === 2 ? "اخترت صورتين" : "اخترت " + files.length + " صور";
    status.classList.toggle("picker__status--error", files.length > max);
    files.slice(0, max).forEach(function (file) {
      var img = document.createElement("img");
      img.className = "thumb";
      img.alt = "";
      img.src = URL.createObjectURL(file);
      img.onload = function () { URL.revokeObjectURL(img.src); };
      previews.appendChild(img);
    });
  });
});
