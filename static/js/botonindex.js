const params = new URLSearchParams(window.location.search);
if (!params.get("semestre") || !params.get("carrera")) {
    window.location.href = "index.html"; // cambia por el nombre de tu página de selección
}

document.querySelector("form").addEventListener("submit", function (e) {
    if (!selectSemestre.value || !selectCarrera.value) {
        e.preventDefault();
        alert("Debes elegir un semestre y una carrera para continuar.");
    }
});