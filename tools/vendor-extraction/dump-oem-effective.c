#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <sepol/policydb/policydb.h>
#include <sepol/policydb/avtab.h>
#include <sepol/policydb/ebitmap.h>
static const char *pn[32];
static int perm(char *key, void *datum, void *unused) {
    (void)unused;
    unsigned int n=((perm_datum_t*)datum)->s.value;
    if(n>=1 && n<=32) pn[n-1]=key;
    return 0;
}
int main(int argc,char **argv) {
    if(argc<3) return 2;
    policydb_t p; policy_file_t pf; policydb_init(&p); policy_file_init(&pf);
    pf.type=PF_USE_STDIO; pf.fp=fopen(argv[1],"rb");
    if(!pf.fp || policydb_read(&p,&pf,0)) return 3;
    fclose(pf.fp);
    FILE *f=fopen(argv[2],"r"); if(!f)return 4;
    unsigned char *chosen=calloc(p.p_types.nprim,1);
    char name[1024]; int count=0;
    while(fscanf(f,"%1023s",name)==1) {
        type_datum_t *t=hashtab_search(p.p_types.table,name);
        if(!t || t->flavor!=TYPE_TYPE) { fprintf(stderr,"missing concrete type %s\n",name);return 5; }
        chosen[t->s.value-1]=1; count++;
    }
    fclose(f);
    if(!count || !p.attr_type_map || p.te_cond_avtab.nel){fprintf(stderr,"unsupported empty selection, missing maps, or conditional policy\n");return 6;}
    for(unsigned int i=0;i<p.te_avtab.nslot;i++) for(avtab_ptr_t n=p.te_avtab.htable[i];n;n=n->next){
        avtab_key_t k=n->key; avtab_datum_t d=n->datum;
        ebitmap_t *s=&p.attr_type_map[k.source_type-1], *t=&p.attr_type_map[k.target_type-1];
        ebitmap_node_t *sn,*tn; unsigned int si,ti;
        class_datum_t *cl=p.class_val_to_struct[k.target_class-1];
        const char *cn=p.p_class_val_to_name[k.target_class-1];
        memset(pn,0,sizeof(pn));
        if(cl->comdatum)hashtab_map(cl->comdatum->permissions.table,perm,NULL);
        hashtab_map(cl->permissions.table,perm,NULL);
        ebitmap_for_each_positive_bit(s,sn,si) ebitmap_for_each_positive_bit(t,tn,ti){
            if(!chosen[si]&&!chosen[ti])continue;
            const char *a=p.p_type_val_to_name[si], *b=p.p_type_val_to_name[ti];
            if(k.specified & AVTAB_TYPE) {
                printf("%u\t%s\t%s\t%s\t%s\n",k.specified,a,b,cn,p.p_type_val_to_name[d.data-1]);
            } else if(k.specified & AVTAB_XPERMS){
                if(d.xperms->specified==AVTAB_XPERMS_IOCTLDRIVER){
                    for(unsigned int bit=0;bit<256;bit++)if(d.xperms->perms[bit/32]&(1U<<(bit%32)))
                        printf("%u\t%s\t%s\t%s\tioctl:%02x:ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff\n",k.specified,a,b,cn,bit);
                }else if(d.xperms->specified==AVTAB_XPERMS_IOCTLFUNCTION){
                    printf("%u\t%s\t%s\t%s\tioctl:%02x:",k.specified,a,b,cn,d.xperms->driver);
                    for(int word=7;word>=0;word--)printf("%08x",d.xperms->perms[word]);
                    puts("");
                }else {fprintf(stderr,"unsupported extended permission\n");return 7;}
            } else if(k.specified & AVTAB_AV){
                uint32_t mask=k.specified==AVTAB_AUDITDENY?~d.data:d.data;
                for(unsigned int bit=0;bit<32;bit++)if(pn[bit]&&(mask&(1U<<bit)))
                    printf("%u\t%s\t%s\t%s\t%s\n",k.specified,a,b,cn,pn[bit]);
            } else {fprintf(stderr,"unsupported avtab flag %u\n", k.specified);return 8;}
        }
    }
    fprintf(stderr,"selected %d types\n",count);
    free(chosen);policydb_destroy(&p);return 0;
}
