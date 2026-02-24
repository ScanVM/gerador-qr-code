document.addEventListener('DOMContentLoaded', function() {
    const uploadArea = document.getElementById('uploadArea');
    const fileInput = document.getElementById('fileInput');
    const loading = document.getElementById('loading');
    const resultsSection = document.getElementById('resultsSection');
    const qrGrid = document.getElementById('qrGrid');
    const qrCount = document.getElementById('qrCount');
    const downloadAllBtn = document.getElementById('downloadAllBtn');
    const deleteAllBtn = document.getElementById('deleteAllBtn');
    const errorMessage = document.getElementById('errorMessage');

    // Drag and drop handlers
    uploadArea.addEventListener('dragover', function(e) {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });

    uploadArea.addEventListener('dragleave', function(e) {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
    });

    uploadArea.addEventListener('drop', function(e) {
        e.preventDefault();
        uploadArea.classList.remove('dragover');

        const files = e.dataTransfer.files;
        if (files.length > 0) {
            handleFile(files[0]);
        }
    });

    // Click to upload - only trigger if not clicking the button/label
    uploadArea.addEventListener('click', function(e) {
        if (e.target.closest('.upload-button')) {
            return;
        }
        fileInput.click();
    });

    fileInput.addEventListener('change', function() {
        if (fileInput.files.length > 0) {
            handleFile(fileInput.files[0]);
            fileInput.value = '';
        }
    });

    // Download all button
    downloadAllBtn.addEventListener('click', function() {
        window.location.href = '/download-all';
    });

    // Delete all button
    deleteAllBtn.addEventListener('click', function() {
        if (!confirm('Tem certeza que deseja apagar todas as placas?')) {
            return;
        }

        fetch('/delete-all', { method: 'DELETE' })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    qrGrid.innerHTML = '';
                    qrCount.textContent = '0';
                    resultsSection.classList.remove('active');
                }
            })
            .catch(error => {
                showError('Erro ao apagar placas.');
                console.error('Error:', error);
            });
    });

    function handleFile(file) {
        if (!file.name.endsWith('.csv')) {
            showError('Por favor, selecione um arquivo CSV.');
            return;
        }

        uploadFile(file);
    }

    function uploadFile(file) {
        const formData = new FormData();
        formData.append('file', file);

        // Show loading, hide upload area and results
        uploadArea.style.display = 'none';
        loading.classList.add('active');
        resultsSection.classList.remove('active');

        fetch('/upload', {
            method: 'POST',
            body: formData
        })
        .then(response => response.json())
        .then(data => {
            loading.classList.remove('active');
            uploadArea.style.display = 'block';

            if (data.error) {
                showError(data.error);
                return;
            }

            displayResults(data.files, data.discarded_rows || 0);
        })
        .catch(error => {
            loading.classList.remove('active');
            uploadArea.style.display = 'block';
            showError('Erro ao processar o arquivo. Tente novamente.');
            console.error('Error:', error);
        });
    }

    function displayResults(files, discardedRows) {
        qrGrid.innerHTML = '';
        qrCount.textContent = files.length;

        files.forEach(file => {
            const card = document.createElement('div');
            card.className = 'qr-card';
            card.dataset.filename = file.filename;

            card.innerHTML = `
                <img src="/output/${file.filename}" alt="Placa - ${file.nome}">
                <h3>${escapeHtml(file.nome)}</h3>
                <span class="link">${escapeHtml(file.link)}</span>
                <div class="card-actions">
                    <a href="/download/${file.filename}" class="btn-download">
                        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                            <polyline points="7 10 12 15 17 10"></polyline>
                            <line x1="12" y1="15" x2="12" y2="3"></line>
                        </svg>
                        Download
                    </a>
                    <button class="btn-delete" onclick="deleteQRCode('${file.filename}')">
                        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <polyline points="3 6 5 6 21 6"></polyline>
                            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                        </svg>
                        Apagar
                    </button>
                </div>
            `;

            qrGrid.appendChild(card);
        });

        resultsSection.classList.add('active');

        if (discardedRows > 0) {
            showError(`${discardedRows} linha(s) foram ignoradas por falta de "nome" ou "link".`);
        }
    }

    // Global function for delete button
    window.deleteQRCode = function(filename) {
        fetch(`/delete/${filename}`, { method: 'DELETE' })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    const card = document.querySelector(`.qr-card[data-filename="${filename}"]`);
                    if (card) {
                        card.remove();
                        const currentCount = parseInt(qrCount.textContent) - 1;
                        qrCount.textContent = currentCount;

                        if (currentCount === 0) {
                            resultsSection.classList.remove('active');
                        }
                    }
                }
            })
            .catch(error => {
                showError('Erro ao apagar placa.');
                console.error('Error:', error);
            });
    };

    function showError(message) {
        errorMessage.textContent = message;
        errorMessage.classList.add('active');

        setTimeout(() => {
            errorMessage.classList.remove('active');
        }, 5000);
    }

    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
});
