#include <stdio.h>
#include <stdlib.h>
int cmp(const void *a, const void *b) { return *(const int *)a - *(const int *)b; }
void merge(int a[], int l, int m, int r) {
    int n1 = m - l + 1, n2 = r - m, i, j, k;
    int *L = malloc(n1 * sizeof(int)), *R = malloc(n2 * sizeof(int));
    for (i = 0; i < n1; i++) L[i] = a[l + i];
    for (j = 0; j < n2; j++) R[j] = a[m + 1 + j];
    i = j = 0; k = l;
    while (i < n1 && j < n2) a[k++] = (L[i] <= R[j]) ? L[i++] : R[j++];
    while (i < n1) a[k++] = L[i++];
    while (j < n2) a[k++] = R[j++];
    free(L); free(R);
}
void merge_sort(int a[], int l, int r) { if (l < r) { int m = l + (r - l) / 2; merge_sort(a, l, m); merge_sort(a, m + 1, r); merge(a, l, m, r); } }
int main() {
    int v[] = {38, 27, 43, 3, 9, 82, 10, -5, 0, 27};
    int w[] = {5, 1, 4, 2, 3};
    int n = sizeof v / sizeof v[0];
    merge_sort(v, 0, n - 1);
    for (int i = 0; i < n; i++) printf("%d%c", v[i], i == n - 1 ? '\n' : ' ');
    qsort(w, 5, sizeof(int), cmp);
    for (int i = 0; i < 5; i++) printf("%d ", w[i]);
    long long grande = 1;
    for (int i = 0; i < 40; i++) grande *= 2;
    printf("\n2^40 = %lld\n", grande);
    return 0;
}
